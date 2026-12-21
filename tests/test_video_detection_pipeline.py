"""Generated video, actual PostgreSQL, deterministic detector and opt-in YOLO."""

from dataclasses import replace
from pathlib import Path
from uuid import uuid4

import cv2
import numpy as np
import pytest
from sqlalchemy import delete, event
from sqlalchemy.exc import IntegrityError

from src.database.connection import SessionLocal
from src.database.models import DetectionRecord, Project, Video
from src.database.repositories import DetectionRepository
from src.detection import (
    BoundingBox, Detection, DetectionResult, DetectionRunProvenance, DetectionService,
    DetectorInterface, DetectionInferenceError, YOLODetectorConfig, file_sha256,
)
from src.services import (
    DetectionRunCancelled, EntityNotFoundError, VideoDetectionOptions,
    VideoDetectionPipeline, VideoDetectionPipelineError,
)
from src.video.playback import VideoPlaybackEngine


@pytest.fixture
def imported_video(tmp_path):
    path = tmp_path / "synthetic.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (64, 48))
    try:
        assert writer.isOpened()
        for index in range(7):
            writer.write(np.full((48, 64, 3), index * 20, dtype=np.uint8))
    finally:
        writer.release()
    with SessionLocal.begin() as session:
        project = Project(name=f"UBAAS 6.3.4 test {uuid4()}")
        video = Video(project=project, filename=path.name, file_path=str(path), width=64,
                      height=48, fps=10, duration=.7, file_size=path.stat().st_size)
        session.add(project)
        session.flush()
        project_id, vid = project.id, video.id
    try:
        yield vid, path
    finally:
        with SessionLocal.begin() as session:
            session.execute(delete(Project).where(Project.id == project_id))


class FakeDetector(DetectorInterface):
    def __init__(self, fail_at=None):
        self.seen = []
        self.results = []
        self.closed = False
        self.fail_at = fail_at

    @property
    def model_name(self):
        return "test.pt"

    def detect(self, frame):
        self.seen.append((frame.frame_index, frame.timestamp, round(float(frame.image.mean()))))
        if frame.frame_index == self.fail_at:
            raise RuntimeError("intentional inference failure")
        detections = () if frame.frame_index % 2 else (
            Detection(BoundingBox(1.5, 2.5, 40, 42), 0, "person", 0.9),
        )
        result = DetectionResult(frame.frame_index, frame.timestamp, frame.width, frame.height,
                                 detections, self.model_name, 5.0)
        self.results.append(result)
        return result

    def close(self):
        self.closed = True


@pytest.fixture
def backend():
    return FakeDetector()


@pytest.fixture
def detector(backend):
    service = DetectionService(backend)
    try:
        yield service
    finally:
        service.close()


@pytest.fixture
def metadata():
    return DetectionRunProvenance("test", "test.pt", "v1", {"classes": [0]},
                                  {"device": "cpu"}, "nominal_fps")


@pytest.fixture
def pipeline():
    return VideoDetectionPipeline(SessionLocal, max_batch_size=4)


def states(video_id):
    with SessionLocal() as session:
        return [(r.id, r.status) for r in DetectionRepository(session).list_runs(video_id)]


def saved_indices(run_id):
    with SessionLocal() as session:
        return [f.frame_index for f in DetectionRepository(session).list_frames(run_id)]


@pytest.mark.parametrize("kwargs", [
    {"start_frame": -1}, {"start_frame": True}, {"end_frame": 0},
    {"start_frame": 3, "end_frame": 3}, {"frame_step": 0}, {"frame_step": True},
    {"batch_size": 0}, {"max_frames": 0}, {"max_frames": 1.5},
])
def test_invalid_options(kwargs):
    with pytest.raises(VideoDetectionPipelineError):
        VideoDetectionOptions(**kwargs)


def test_lazy_selection_and_relative_stride():
    options = VideoDetectionOptions(start_frame=1, end_frame=8, frame_step=3, max_frames=2)
    assert options.selection(10) == range(1, 7, 3)
    assert list(options.selection(10)) == [1, 4]
    assert len(VideoDetectionOptions().selection(10**9)) == 10**9


@pytest.mark.parametrize("options", [VideoDetectionOptions(start_frame=7),
                                     VideoDetectionOptions(end_frame=8)])
def test_outside_selection(options):
    with pytest.raises(VideoDetectionPipelineError):
        options.selection(7)


def test_full_video_round_trip_and_progress(pipeline, imported_video, detector, backend, metadata):
    vid, path = imported_video
    updates = []
    def on_progress(update):
        # Verify callbacks report committed counts visible in a separate session.
        assert len(saved_indices(update.run_id)) == update.committed_frames
        updates.append(update)
    report = pipeline.run(vid, detector, metadata, VideoDetectionOptions(batch_size=3),
                          on_progress=on_progress)
    run_id = report.summary.state.run_id
    assert report.summary.state.status == "completed"
    assert report.summary.processed_frames == 7
    assert report.summary.detection_count == 4 and report.summary.empty_frames == 3
    assert report.summary.total_processing_time_ms == 35
    assert report.source_frame_count == 7 and report.nominal_fps == 10
    assert report.progress.decoded_frames == 7 and report.progress.fraction == 1
    assert [u.committed_frames for u in updates] == [0, 3, 6, 7]
    assert [u.detection_count for u in updates] == [0, 2, 3, 4]
    assert [u.last_committed_frame_index for u in updates] == [None, 2, 5, 6]
    assert [x[0] for x in backend.seen] == list(range(7))
    assert [x[1] for x in backend.seen] == pytest.approx([i / 10 for i in range(7)])
    assert [x[2] for x in backend.seen] == pytest.approx([i * 20 for i in range(7)], abs=2)
    assert not detector.is_closed  # Caller retains ownership.
    with SessionLocal() as session:
        repo = DetectionRepository(session)
        run = repo.get_run(run_id)
        assert run.source_sha256 == file_sha256(path)
        assert run.timestamp_basis == "nominal_fps"
        assert run.configuration["video_pipeline"]["planned_frames"] == 7
        assert run.configuration["video_pipeline"]["decoder_fps"] == 10
        assert run.configuration["classes"] == [0]
        assert [repo.get_result(run_id, i) for i in range(7)] == backend.results
    assert "video_pipeline" not in metadata.configuration


def test_sampling_retains_source_indices_and_times(pipeline, imported_video, detector, backend, metadata):
    vid, _ = imported_video
    options = VideoDetectionOptions(start_frame=1, end_frame=7, frame_step=2, max_frames=2, batch_size=1)
    report = pipeline.run(vid, detector, metadata, options)
    assert [x[0] for x in backend.seen] == [1, 3]
    assert [x[1] for x in backend.seen] == pytest.approx([0.1, 0.3])
    assert report.progress.planned_frames == 2 and report.progress.decoded_frames == 4
    assert report.summary.empty_frames == 2 and report.summary.last_frame_index == 3
    assert saved_indices(report.summary.state.run_id) == [1, 3]


def test_end_exclusive_and_tail_batch(pipeline, imported_video, detector, backend, metadata):
    vid, _ = imported_video
    report = pipeline.run(vid, detector, metadata, VideoDetectionOptions(
        start_frame=2, end_frame=6, frame_step=3, batch_size=4))
    assert [x[0] for x in backend.seen] == [2, 5]
    assert report.progress.decoded_frames == 6
    assert report.summary.processed_frames == 2


def test_repeated_runs_independent(pipeline, imported_video, detector, metadata):
    vid, _ = imported_video
    options = VideoDetectionOptions(max_frames=1, batch_size=1)
    first = pipeline.run(vid, detector, metadata, options)
    second = pipeline.run(vid, detector, metadata, options)
    assert first.summary.state.run_id != second.summary.state.run_id
    assert saved_indices(first.summary.state.run_id) == saved_indices(second.summary.state.run_id) == [0]


@pytest.mark.parametrize("changes", [
    {"model_name": "wrong.pt"}, {"timestamp_basis": "pts"},
    {"source_sha256": "a" * 64}, {"configuration": {"video_pipeline": {}}},
])
def test_bad_provenance_preflight_no_run(pipeline, imported_video, detector, metadata, changes):
    vid, _ = imported_video
    with pytest.raises(VideoDetectionPipelineError):
        pipeline.run(vid, detector, replace(metadata, **changes), VideoDetectionOptions(batch_size=1))
    assert states(vid) == []


@pytest.mark.parametrize("field,value", [
    ("fps", None), ("fps", 20), ("width", 100), ("height", 100), ("file_size", 1),
])
def test_imported_metadata_mismatch(pipeline, imported_video, detector, metadata, field, value):
    vid, _ = imported_video
    with SessionLocal.begin() as session:
        setattr(session.get(Video, vid), field, value)
    with pytest.raises(VideoDetectionPipelineError):
        pipeline.run(vid, detector, metadata, VideoDetectionOptions(batch_size=1))
    assert states(vid) == []


def test_missing_source_and_unknown_video(pipeline, imported_video, detector, metadata):
    vid, path = imported_video
    path.unlink()
    with pytest.raises(VideoDetectionPipelineError, match="missing"):
        pipeline.run(vid, detector, metadata, VideoDetectionOptions(batch_size=1))
    with pytest.raises(EntityNotFoundError):
        pipeline.run(2**31 - 1, detector, metadata, VideoDetectionOptions(batch_size=1))
    assert states(vid) == []


def test_batch_limit_and_closed_service(pipeline, imported_video, detector, metadata):
    vid, _ = imported_video
    with pytest.raises(VideoDetectionPipelineError, match="Batch size"):
        pipeline.run(vid, detector, metadata, VideoDetectionOptions(batch_size=5))
    detector.close()
    with pytest.raises(VideoDetectionPipelineError, match="open DetectionService"):
        pipeline.run(vid, detector, metadata, VideoDetectionOptions(batch_size=1))
    assert states(vid) == []


def test_cancel_before_run(pipeline, imported_video, detector, metadata):
    vid, _ = imported_video
    with pytest.raises(DetectionRunCancelled):
        pipeline.run(vid, detector, metadata, VideoDetectionOptions(batch_size=1),
                     should_cancel=lambda: True)
    assert states(vid) == []


def test_cancel_after_commit(pipeline, imported_video, detector, metadata):
    vid, _ = imported_video
    updates = []
    with pytest.raises(DetectionRunCancelled) as error:
        pipeline.run(vid, detector, metadata, VideoDetectionOptions(batch_size=2),
                     on_progress=updates.append,
                     should_cancel=lambda: bool(updates and updates[-1].committed_frames >= 2))
    run_id = updates[-1].run_id
    assert states(vid) == [(run_id, "cancelled")]
    assert saved_indices(run_id) == [0, 1]
    assert f"run ID: {run_id}" in error.value.__notes__[-1]


def test_cancel_discards_uncommitted_batch(pipeline, imported_video, detector, backend, metadata):
    vid, _ = imported_video
    with pytest.raises(DetectionRunCancelled):
        pipeline.run(vid, detector, metadata, VideoDetectionOptions(batch_size=3),
                     should_cancel=lambda: len(backend.seen) >= 2)
    [(run_id, status)] = states(vid)
    assert status == "cancelled"
    assert saved_indices(run_id) == []


def test_inference_failure_keeps_prior_batch(pipeline, imported_video, metadata):
    vid, _ = imported_video
    backend = FakeDetector(fail_at=3)
    detector = DetectionService(backend)
    try:
        with pytest.raises(DetectionInferenceError, match="intentional"):
            pipeline.run(vid, detector, metadata, VideoDetectionOptions(batch_size=2))
        [(run_id, status)] = states(vid)
        assert status == "failed"
        assert saved_indices(run_id) == [0, 1]
        assert not detector.is_closed
    finally:
        detector.close()


def test_database_failure_keeps_prior_batch(pipeline, imported_video, detector, metadata):
    vid, _ = imported_video
    def corrupt(mapper, connection, target):
        if target.frame.frame_index == 2:
            target.confidence = -1
    event.listen(DetectionRecord, "before_insert", corrupt)
    try:
        with pytest.raises(IntegrityError):
            pipeline.run(vid, detector, metadata, VideoDetectionOptions(batch_size=2))
    finally:
        event.remove(DetectionRecord, "before_insert", corrupt)
    [(run_id, status)] = states(vid)
    assert status == "failed" and saved_indices(run_id) == [0, 1]


def test_progress_callback_failure(pipeline, imported_video, detector, metadata):
    vid, _ = imported_video
    def callback(update):
        if update.committed_frames:
            raise RuntimeError("callback failed")
    with pytest.raises(RuntimeError, match="callback failed"):
        pipeline.run(vid, detector, metadata, VideoDetectionOptions(batch_size=2), on_progress=callback)
    [(run_id, status)] = states(vid)
    assert status == "failed" and saved_indices(run_id) == [0, 1]


@pytest.mark.parametrize("failure", ["eof", "index", "dimensions"])
def test_decoder_failure_and_release(pipeline, imported_video, detector, metadata, monkeypatch, failure):
    import src.services.video_detection_pipeline as module
    vid, _ = imported_video
    players = []
    class BrokenPlayer(VideoPlaybackEngine):
        def __init__(self):
            super().__init__()
            players.append(self)
        def read_frame(self):
            image = super().read_frame()
            if self.current_frame_index == 2:
                if failure == "eof":
                    return None
                if failure == "index":
                    self._current_frame_index += 1
                if failure == "dimensions":
                    return image[:10, :10]
            return image
    monkeypatch.setattr(module, "VideoPlaybackEngine", BrokenPlayer)
    with pytest.raises(VideoDetectionPipelineError):
        pipeline.run(vid, detector, metadata, VideoDetectionOptions(batch_size=2))
    [(run_id, status)] = states(vid)
    assert status == "failed" and saved_indices(run_id) == [0, 1]
    assert len(players) == 1 and not players[0].is_opened


def test_source_change_never_reports_completed(pipeline, imported_video, detector, metadata):
    vid, path = imported_video
    def mutate(update):
        if update.committed_frames == 7:
            with path.open("ab") as handle:
                handle.write(b"changed")
    with pytest.raises(VideoDetectionPipelineError, match="changed during processing"):
        pipeline.run(vid, detector, metadata, VideoDetectionOptions(batch_size=4), on_progress=mutate)
    [(run_id, status)] = states(vid)
    assert status == "failed" and saved_indices(run_id) == list(range(7))


def test_run_yolo_owns_detector_and_hashes(pipeline, imported_video, tmp_path, monkeypatch):
    import src.services.video_detection_pipeline as module
    vid, path = imported_video
    weights = tmp_path / "test.pt"
    weights.write_bytes(b"test checkpoint bytes")
    fake = FakeDetector()
    monkeypatch.setattr(module, "YOLODetector", lambda config: fake)
    report = pipeline.run_yolo(vid, YOLODetectorConfig(model_path=weights),
                               VideoDetectionOptions(max_frames=2, batch_size=2))
    assert fake.closed
    with SessionLocal() as session:
        run = DetectionRepository(session).get_run(report.summary.state.run_id)
        assert run.weights_sha256 == file_sha256(weights)
        assert run.source_sha256 == file_sha256(path)
        assert run.backend == "ultralytics"


def test_run_yolo_closes_on_failure(pipeline, imported_video, tmp_path, monkeypatch):
    import src.services.video_detection_pipeline as module
    vid, _ = imported_video
    weights = tmp_path / "test.pt"
    weights.write_bytes(b"test checkpoint bytes")
    fake = FakeDetector(fail_at=0)
    monkeypatch.setattr(module, "YOLODetector", lambda config: fake)
    with pytest.raises(DetectionInferenceError):
        pipeline.run_yolo(vid, YOLODetectorConfig(model_path=weights), VideoDetectionOptions(batch_size=1))
    assert fake.closed
    assert states(vid)[0][1] == "failed"


def test_cli_help_and_pipeline_dispatch(monkeypatch, capsys, tmp_path):
    import scripts.run_video_detection as cli
    with pytest.raises(SystemExit) as error:
        cli.main(["--help"])
    assert error.value.code == 0
    assert "--video-id" in capsys.readouterr().out

    class DemoPipeline:
        def __init__(self, session_factory):
            pass
        def run_yolo(self, video_id, config, options, on_progress):
            assert video_id == 7 and config.device == "cpu"
            assert options.start_frame == 2 and options.end_frame == 6
            assert options.frame_step == 2 and options.batch_size == 1
            raise DetectionRunCancelled("test cancellation")
    monkeypatch.setattr(cli, "VideoDetectionPipeline", DemoPipeline)
    assert cli.main(["--video-id", "7", "--weights", str(tmp_path / "test.pt"),
                     "--device", "cpu", "--start-frame", "2", "--end-frame", "6",
                     "--frame-step", "2", "--batch-size", "1"]) == 130
    assert "Cancelled" in capsys.readouterr().err


def test_real_yolo_sampled_video_to_database(imported_video, tmp_path):
    """Opt-in genuine model, generated multi-frame source, committed sampled results."""
    import os
    vid, _ = imported_video
    weights = os.environ.get("UBAAS_YOLO_WEIGHTS")
    if not weights:
        pytest.skip("Set UBAAS_YOLO_WEIGHTS for genuine checkpoint inference.")
    assert Path(weights).is_file()
    sample = os.environ.get("UBAAS_YOLO_SAMPLE_IMAGE")
    if sample:
        image = cv2.imdecode(np.fromfile(sample, dtype=np.uint8), cv2.IMREAD_COLOR)
        assert image is not None
        image = cv2.resize(image, (640, 480))
    else:
        image = np.zeros((480, 640, 3), dtype=np.uint8)
    path = tmp_path / "real-source.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (640, 480))
    try:
        assert writer.isOpened()
        for _ in range(5):
            writer.write(image)
    finally:
        writer.release()
    with SessionLocal.begin() as session:
        video = session.get(Video, vid)
        video.file_path = str(path)
        video.filename = path.name
        video.width, video.height, video.duration = 640, 480, .5
        video.file_size = path.stat().st_size
    pipeline = VideoDetectionPipeline(SessionLocal)
    updates = []
    report = pipeline.run_yolo(vid, YOLODetectorConfig(
        model_path=weights, device=os.environ.get("UBAAS_YOLO_DEVICE", "cpu")),
        VideoDetectionOptions(frame_step=2, batch_size=2), on_progress=updates.append)
    run_id = report.summary.state.run_id
    assert report.summary.state.status == "completed"
    assert report.summary.processed_frames == 3
    assert [u.committed_frames for u in updates] == [0, 2, 3]
    assert saved_indices(run_id) == [0, 2, 4]
    if sample:
        assert report.summary.detection_count > 0
    with SessionLocal() as session:
        repo = DetectionRepository(session)
        run = repo.get_run(run_id)
        assert run.source_sha256 == file_sha256(path)
        assert run.weights_sha256 == file_sha256(weights)
        results = [repo.get_result(run_id, index) for index in [0, 2, 4]]
        assert [r.timestamp for r in results] == pytest.approx([0, .2, .4])
        assert all(r.frame_width == 640 and r.frame_height == 480 for r in results)
        assert sum(r.detection_count for r in results) == report.summary.detection_count


def test_cli_success_commits_and_reports_json(imported_video, tmp_path, monkeypatch, capsys):
    import json
    import scripts.run_video_detection as cli
    import src.services.video_detection_pipeline as module

    vid, path = imported_video
    weights = tmp_path / "test.pt"
    weights.write_bytes(b"test checkpoint bytes")
    fake = FakeDetector()
    monkeypatch.setattr(module, "YOLODetector", lambda config: fake)
    status = cli.main(["--video-id", str(vid), "--weights", str(weights),
                       "--device", "cpu", "--start-frame", "1", "--frame-step", "2",
                       "--max-frames", "2", "--batch-size", "1"])
    assert status == 0 and fake.closed
    captured = capsys.readouterr()
    report = json.loads(captured.out)
    run_id = report["summary"]["state"]["run_id"]
    assert report["summary"]["state"]["status"] == "completed"
    assert report["progress"]["committed_frames"] == 2
    assert "2/2 frames committed" in captured.err
    assert saved_indices(run_id) == [1, 3]
    with SessionLocal() as session:
        assert DetectionRepository(session).get_run(run_id).source_sha256 == file_sha256(path)


def test_cli_invalid_selection_returns_error_without_run(imported_video, tmp_path, monkeypatch, capsys):
    import scripts.run_video_detection as cli
    import src.services.video_detection_pipeline as module

    vid, _ = imported_video
    weights = tmp_path / "test.pt"
    weights.write_bytes(b"test checkpoint bytes")
    fake = FakeDetector()
    monkeypatch.setattr(module, "YOLODetector", lambda config: fake)
    assert cli.main(["--video-id", str(vid), "--weights", str(weights), "--end-frame", "999"]) == 1
    assert "outside the reported source frame range" in capsys.readouterr().err
    assert states(vid) == [] and fake.closed
