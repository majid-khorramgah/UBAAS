"""Integration tests with committed test-only rows, removed by fixture cleanup.

Run against a migrated disposable/development PostgreSQL database.
"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timezone
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import delete, event

from src.database.connection import SessionLocal
from src.database.models import DetectionRecord, Project, Video
from src.database.repositories import DetectionRepository, DetectionRepositoryError, DuplicateDetectionFrameError, DetectionRunNotFoundError
from src.detection import BoundingBox, Detection, DetectionResult, DetectionRunProvenance
from src.services import (
    DetectionPersistenceService, DetectionRunCancelled, InvalidDetectionRunStateError,
)


@pytest.fixture
def video_id():
    # The service owns independent transactions, so use committed unique
    # fixture rows. Delete only this test project; database cascades clean up.
    with SessionLocal.begin() as session:
        project = Project(name=f"UBAAS 6.3.3 test {uuid4()}")
        video = Video(project=project, filename="synthetic.mp4", file_path="test-only.mp4",
                      width=640, height=480, fps=10, duration=5)
        session.add(project)
        session.flush()
        project_id, vid = project.id, video.id
    try:
        yield vid
    finally:
        with SessionLocal.begin() as session:
            session.execute(delete(Project).where(Project.id == project_id))


@pytest.fixture
def service():
    return DetectionPersistenceService(SessionLocal, max_batch_size=3)


@pytest.fixture
def provenance():
    return DetectionRunProvenance(
        backend="test", model_name="test.pt", model_version="v1",
        configuration={"classes": [0]}, environment={"device": "cpu"},
        timestamp_basis="nominal_fps", weights_sha256="a" * 64, source_sha256="b" * 64,
    )


@pytest.fixture
def running(service, video_id, provenance):
    return service.open_run(video_id, provenance).run_id


def result(index=0, empty=False, **changes):
    values = dict(frame_index=index, timestamp=index / 10, frame_width=640, frame_height=480,
                  model_name="test.pt", processing_time_ms=12.5,
                  detections=() if empty else (Detection(BoundingBox(1, 2, 4, 8), 0, "person", 0.9),
                                               Detection(BoundingBox(10, 20, 40, 80), 0, "person", 0.8)))
    values.update(changes)
    return DetectionResult(**values)


def test_create_start_complete(service, video_id, provenance):
    pending = service.create_run(video_id, provenance)
    assert pending.status == "pending"
    assert pending.started_at is None and pending.finished_at is None
    with SessionLocal() as session:
        db_run = DetectionRepository(session).get_run(pending.run_id)
        assert db_run.status == "pending"
        assert db_run.configuration == provenance.configuration
        assert db_run.environment == provenance.environment
        assert db_run.model_version == "v1"
        assert db_run.weights_sha256 == "a" * 64 and db_run.source_sha256 == "b" * 64
    started = service.start_run(pending.run_id)
    assert started.status == "running" and started.started_at.tzinfo is not None
    saved = service.save_result(started.run_id, result())
    assert saved.frame_id > 0 and saved.frame_index == 0 and saved.detection_count == 2
    finished = service.complete_run(started.run_id)
    assert finished.status == "completed"
    assert finished.started_at == started.started_at
    assert finished.finished_at >= started.started_at
    with SessionLocal() as session:
        repo = DetectionRepository(session)
        assert repo.get_run(pending.run_id).status == "completed"
        assert repo.get_result(pending.run_id, 0) == result()


def test_open_commits_running_and_utc(service, video_id, provenance):
    state = service.open_run(video_id, provenance)
    assert state.status == "running"
    assert state.started_at.tzinfo == timezone.utc
    assert state.finished_at is None
    assert service.get_summary(state.run_id).state == state


def test_pending_cancellation(service, video_id, provenance):
    state = service.create_run(video_id, provenance)
    cancelled = service.cancel_run(state.run_id)
    assert cancelled.status == "cancelled"
    assert cancelled.started_at == cancelled.finished_at
    assert service.get_summary(state.run_id).processed_frames == 0


@pytest.mark.parametrize("operation", ["complete_run", "fail_run", "save_result"])
def test_pending_invalid_operations(service, video_id, provenance, operation):
    state = service.create_run(video_id, provenance)
    args = (state.run_id, result()) if operation == "save_result" else (state.run_id,)
    with pytest.raises(InvalidDetectionRunStateError):
        getattr(service, operation)(*args)
    assert service.get_summary(state.run_id).state.status == "pending"


def test_repeated_start_rejected(service, running):
    with pytest.raises(InvalidDetectionRunStateError):
        service.start_run(running)


@pytest.mark.parametrize("target", ["completed", "failed", "cancelled"])
def test_terminal_immutable(service, running, target):
    service.save_result(running, result())
    operation = {"completed": "complete_run", "failed": "fail_run", "cancelled": "cancel_run"}[target]
    state = getattr(service, operation)(running)
    for method in ("start_run", "complete_run", "fail_run", "cancel_run"):
        with pytest.raises(InvalidDetectionRunStateError):
            getattr(service, method)(running)
    with pytest.raises(InvalidDetectionRunStateError):
        service.save_result(running, result(1))
    summary = service.get_summary(running)
    assert summary.state == state and summary.processed_frames == 1


def test_statistics_zero_and_missing(service, running):
    summary = service.get_summary(running)
    assert (summary.processed_frames, summary.detection_count, summary.empty_frames,
            summary.total_processing_time_ms, summary.last_frame_index) == (0, 0, 0, 0.0, None)
    assert service.get_summary(2**63 - 1) is None
    with pytest.raises(DetectionRunNotFoundError):
        service.save_result(2**63 - 1, result())


def test_batch_summary_scoped(service, video_id, provenance, running):
    other = service.open_run(video_id, provenance).run_id
    service.save_result(other, result(4))
    saved = service.save_results(running, [result(4), result(0, empty=True), result(2)])
    assert [s.frame_index for s in saved] == [4, 0, 2]
    assert [s.detection_count for s in saved] == [2, 0, 2]
    summary = service.get_summary(running)
    assert (summary.processed_frames, summary.detection_count, summary.empty_frames,
            summary.total_processing_time_ms, summary.last_frame_index) == (3, 4, 1, 37.5, 4)
    assert service.get_summary(other).detection_count == 2
    with SessionLocal() as session:
        assert DetectionRepository(session).get_result(running, 0) == result(0, empty=True)


@pytest.mark.parametrize("bad_results", [[], (), None, "invalid", [None]*4])
def test_bounded_batch_validation(service, running, bad_results):
    with pytest.raises(ValueError):
        service.save_results(running, bad_results)
    assert service.get_summary(running).processed_frames == 0


@pytest.mark.parametrize("batch_size", [0, -1, True, 2.5])
def test_invalid_batch_size(batch_size):
    with pytest.raises(ValueError):
        DetectionPersistenceService(SessionLocal, max_batch_size=batch_size)


def test_duplicate_batch_rolls_back_but_prior_batch_remains(service, running):
    service.save_result(running, result(0))
    with pytest.raises(DuplicateDetectionFrameError):
        service.save_results(running, [result(1), result(0)])
    assert service.get_summary(running).processed_frames == 1
    with SessionLocal() as session:
        assert DetectionRepository(session).get_frame(running, 1) is None
    service.save_results(running, [result(1), result(2)])
    assert service.get_summary(running).processed_frames == 3


def test_duplicate_inside_batch_rolls_back(service, running):
    with pytest.raises(DuplicateDetectionFrameError):
        service.save_results(running, [result(1), result(1)])
    assert service.get_summary(running).processed_frames == 0


def test_invalid_second_result_rolls_back(service, running):
    with pytest.raises(DetectionRepositoryError):
        service.save_results(running, [result(1), result(2, model_name="other.pt")])
    summary = service.get_summary(running)
    assert summary.processed_frames == 0 and summary.state.status == "running"


def test_database_failure_rolls_back_whole_batch(service, running):
    service.save_result(running, result(0))

    def corrupt(mapper, connection, target):
        if target.frame.frame_index == 2:
            target.confidence = -1

    from sqlalchemy.exc import IntegrityError
    event.listen(DetectionRecord, "before_insert", corrupt)
    try:
        with pytest.raises(IntegrityError):
            service.save_results(running, [result(1), result(2)])
    finally:
        event.remove(DetectionRecord, "before_insert", corrupt)
    assert service.get_summary(running).processed_frames == 1
    service.save_results(running, [result(1), result(2)])
    assert service.get_summary(running).processed_frames == 3


def test_managed_run_success(service, video_id, provenance):
    with service.managed_run(video_id, provenance) as run_id:
        assert service.get_summary(run_id).state.status == "running"
        service.save_result(run_id, result())
    assert service.get_summary(run_id).state.status == "completed"


def test_managed_run_failure_preserves_original_exception(service, video_id, provenance):
    original = RuntimeError("test inference failure")
    with pytest.raises(RuntimeError) as error:
        with service.managed_run(video_id, provenance) as run_id:
            service.save_result(run_id, result())
            raise original
    assert error.value is original
    summary = service.get_summary(run_id)
    assert summary.state.status == "failed" and summary.processed_frames == 1


@pytest.mark.parametrize("signal", [DetectionRunCancelled, KeyboardInterrupt])
def test_managed_run_cancellation(service, video_id, provenance, signal):
    with pytest.raises(signal):
        with service.managed_run(video_id, provenance) as run_id:
            service.save_result(run_id, result())
            raise signal("stop")
    summary = service.get_summary(run_id)
    assert summary.state.status == "cancelled" and summary.processed_frames == 1


def test_finalization_failure_preserves_original_and_note(service, video_id, provenance, monkeypatch):
    def fail(_):
        raise ConnectionError("simulated unavailable database")
    monkeypatch.setattr(service, "fail_run", fail)
    original = RuntimeError("primary")
    with pytest.raises(RuntimeError) as error:
        with service.managed_run(video_id, provenance) as run_id:
            raise original
    assert error.value is original
    assert "terminal status could not be confirmed" in error.value.__notes__[0]
    assert service.get_summary(run_id).state.status == "running"


def test_failed_create_does_not_insert_run(service, video_id, provenance):
    with pytest.raises(DetectionRepositoryError):
        service.open_run(video_id, replace(provenance, model_version=""))
    with SessionLocal() as session:
        assert DetectionRepository(session).list_runs(video_id) == []


def test_provenance_json_snapshot(service, video_id, provenance):
    state = service.open_run(video_id, provenance)
    provenance.configuration["classes"].append(1)
    with SessionLocal() as session:
        assert DetectionRepository(session).get_run(state.run_id).configuration == {"classes": [0]}


def test_concurrent_duplicate_writers(service, running):
    barrier = Barrier(2)
    def write():
        barrier.wait(timeout=10)
        try:
            service.save_result(running, result())
            return "saved"
        except DuplicateDetectionFrameError:
            return "duplicate"
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(write)
        second = pool.submit(write)
        outcomes = sorted([first.result(timeout=20), second.result(timeout=20)])
    assert outcomes == ["duplicate", "saved"]
    assert service.get_summary(running).processed_frames == 1


def test_inference_outside_service_transaction(service, video_id, provenance):
    # Existing inference component stays independent from persistence.
    import numpy as np
    from src.detection import DetectionService, FrameInput, DetectorInterface

    class TestDetector(DetectorInterface):
        @property
        def model_name(self):
            return "test.pt"
        def detect(self, frame):
            return result(frame.frame_index)
        def close(self):
            pass

    detector = DetectionService(TestDetector())
    with service.managed_run(video_id, provenance) as run_id:
        detected = detector.detect(FrameInput(0, 0, np.zeros((480, 640, 3), dtype=np.uint8)))
        service.save_result(run_id, detected)
    with SessionLocal() as session:
        assert DetectionRepository(session).get_result(run_id, 0) == detected
    detector.close()


def test_concurrent_completion_and_write(service, running):
    barrier = Barrier(2)

    def write():
        barrier.wait(timeout=10)
        try:
            service.save_result(running, result())
            return "saved"
        except InvalidDetectionRunStateError:
            return "terminal"

    def finish():
        barrier.wait(timeout=10)
        return service.complete_run(running)

    with ThreadPoolExecutor(max_workers=2) as pool:
        writer = pool.submit(write)
        finisher = pool.submit(finish)
        outcome = writer.result(timeout=20)
        assert finisher.result(timeout=20).status == "completed"
    summary = service.get_summary(running)
    assert summary.state.status == "completed"
    assert summary.processed_frames == (1 if outcome == "saved" else 0)


def test_real_checkpoint_single_frame_persistence(service, video_id, tmp_path):
    """Opt-in genuine YOLO output -> committed DB -> reconstructed result."""
    import os
    from pathlib import Path
    import cv2
    import numpy as np
    from src.detection import (
        YOLODetectorConfig, YOLODetector, DetectionService, FrameInput,
        capture_yolo_provenance, file_sha256,
    )

    weight_path = os.environ.get("UBAAS_YOLO_WEIGHTS")
    if not weight_path:
        pytest.skip("Set UBAAS_YOLO_WEIGHTS for genuine checkpoint inference.")
    assert Path(weight_path).is_file()
    sample = os.environ.get("UBAAS_YOLO_SAMPLE_IMAGE")
    if sample:
        image = cv2.imdecode(np.fromfile(sample, dtype=np.uint8), cv2.IMREAD_COLOR)
        assert image is not None
        image = cv2.resize(image, (640, 480))
    else:
        image = np.zeros((480, 640, 3), dtype=np.uint8)

    # Real source bytes and decoded frame; no video-loop orchestration here.
    path = tmp_path / "source.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (640, 480))
    try:
        assert writer.isOpened()
        writer.write(image)
    finally:
        writer.release()
    capture = cv2.VideoCapture(str(path))
    try:
        ok, decoded = capture.read()
        assert ok
    finally:
        capture.release()
    with SessionLocal.begin() as session:
        video = session.get(Video, video_id)
        video.file_path = str(path)
        video.filename = path.name
        video.duration = 0.1
    config = YOLODetectorConfig(model_path=weight_path, device=os.environ.get("UBAAS_YOLO_DEVICE", "cpu"))
    metadata = capture_yolo_provenance(config, source_path=path)
    detector = DetectionService(YOLODetector(config))
    try:
        with service.managed_run(video_id, metadata) as run_id:
            detected = detector.detect(FrameInput(0, 0, decoded))
            service.save_result(run_id, detected)
    finally:
        detector.close()
    if sample:
        assert detected.detection_count > 0
    summary = service.get_summary(run_id)
    assert summary.state.status == "completed"
    assert summary.processed_frames == 1
    assert summary.detection_count == detected.detection_count
    with SessionLocal() as session:
        repo = DetectionRepository(session)
        assert repo.get_result(run_id, 0) == detected
        assert repo.get_run(run_id).source_sha256 == file_sha256(path)
        assert repo.get_run(run_id).weights_sha256 == file_sha256(weight_path)
