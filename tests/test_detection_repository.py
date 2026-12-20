"""Integration tests against a migrated PostgreSQL development/test database."""


import pytest
from sqlalchemy import event
from sqlalchemy.exc import IntegrityError

from src.database.connection import SessionLocal
from src.database.models import DetectionFrame, DetectionRecord, Project, Video
from src.database.repositories import (
    DetectionRepository, DetectionRepositoryError, DetectionRunNotFoundError,
    DuplicateDetectionFrameError,
)
from src.detection.models import BoundingBox, Detection, DetectionResult


@pytest.fixture
def session():
    with SessionLocal() as db:
        try:
            yield db
        finally:
            db.rollback()


@pytest.fixture
def repo(session):
    return DetectionRepository(session)


@pytest.fixture
def video(session):
    project = Project(name="Temporary detection repository test")
    video = Video(project=project, filename="repository-test.mp4", file_path="test-only.mp4",
                  width=640, height=480, fps=10, duration=5)
    session.add(project)
    session.flush()
    return video


def create_run(repo, video, **changes):
    values = dict(video_id=video.id, backend="ultralytics", model_name="yolo11n.pt",
                  model_version="test-v1", configuration={"classes": [0]},
                  environment={"device": "cpu"}, timestamp_basis="nominal_fps",
                  weights_sha256="a" * 64, source_sha256="b" * 64)
    values.update(changes)
    return repo.create_run(**values)


@pytest.fixture
def run(repo, video):
    return create_run(repo, video)


def result(index=2, **changes):
    values = dict(frame_index=index, timestamp=index / 10, frame_width=640,
                  frame_height=480, model_name="yolo11n.pt", processing_time_ms=12.5,
                  detections=(
                      Detection(BoundingBox(1.5, 2.5, 35, 100), 0, "person", 0.9),
                      Detection(BoundingBox(100, 200, 640, 480), 1, "bicycle", 0.6),
                  ))
    values.update(changes)
    return DetectionResult(**values)


def test_create_run_provenance(repo, video, session):
    configuration = {"classes": [0], "threshold": 0.2}
    run = create_run(repo, video, configuration=configuration)
    configuration["classes"].append(1)
    session.expire_all()
    saved = repo.get_run(run.id)
    assert saved.video_id == video.id
    assert saved.configuration == {"classes": [0], "threshold": 0.2}
    assert saved.environment == {"device": "cpu"}
    assert (saved.backend, saved.model_name, saved.model_version) == ("ultralytics", "yolo11n.pt", "test-v1")
    assert saved.weights_sha256 == "a" * 64 and saved.source_sha256 == "b" * 64
    assert saved.timestamp_basis == "nominal_fps"
    assert saved.status == "pending"
    assert saved.started_at is None and saved.finished_at is None


def test_list_runs_scoped_and_ordered(repo, video, session):
    other = Video(project=video.project, filename="other.mp4", file_path="other.mp4", fps=10)
    session.add(other)
    session.flush()
    first = create_run(repo, video)
    create_run(repo, other)
    last = create_run(repo, video)
    assert [r.id for r in repo.list_runs(video.id)] == [first.id, last.id]


@pytest.mark.parametrize("changes", [
    {"backend": " "}, {"model_name": "x" * 256}, {"model_version": ""},
    {"weights_sha256": "A" * 64}, {"source_sha256": "invalid"},
    {"timestamp_basis": "guess"}, {"configuration": []},
    {"configuration": {"threshold": float("nan")}},
    {"configuration": {"nested": {1: "not a string key"}}},
    {"environment": {"device": object()}}, {"video_id": True},
])
def test_invalid_run_metadata(repo, video, changes):
    with pytest.raises(DetectionRepositoryError):
        create_run(repo, video, **changes)
    assert repo.list_runs(video.id) == []


def test_unknown_video(repo, video):
    with pytest.raises(DetectionRepositoryError, match="does not exist"):
        create_run(repo, video, video_id=2**31 - 1)


def test_optional_hashes(repo, video):
    run = create_run(repo, video, source_sha256=None, weights_sha256=None)
    assert run.source_sha256 is None and run.weights_sha256 is None


def test_nominal_fps_required(repo, video, session):
    video.fps = None
    session.flush()
    with pytest.raises(DetectionRepositoryError):
        create_run(repo, video)
    run = create_run(repo, video, timestamp_basis="provided")
    assert repo.save_result(run.id, result()).id


def test_round_trip_original_result(repo, run, session):
    original = result()
    frame = repo.save_result(run.id, original)
    assert frame.id is not None
    assert [row.detection_index for row in frame.detections] == [0, 1]
    session.expire_all()
    assert repo.get_result(run.id, 2) == original
    assert repo.get_frame(run.id, 2).run_id == run.id


def test_empty_frame_distinguished_from_missing(repo, run):
    empty = result(0, detections=())
    repo.save_result(run.id, empty)
    assert repo.get_result(run.id, 0) == empty
    assert repo.get_result(run.id, 1) is None
    assert repo.get_frame(run.id, 1) is None
    assert repo.list_detections(run.id) == []


def test_duplicate_is_not_an_overwrite(repo, run):
    original = result()
    repo.save_result(run.id, original)
    with pytest.raises(DuplicateDetectionFrameError):
        repo.save_result(run.id, result(detections=()))
    assert repo.get_result(run.id, 2) == original
    assert len(repo.list_frames(run.id)) == 1
    assert repo.save_result(run.id, result(3)).id


def test_same_index_in_separate_runs(repo, run, video):
    second = create_run(repo, video)
    repo.save_result(run.id, result())
    repo.save_result(second.id, result(detections=()))
    assert len(repo.get_result(run.id, 2).detections) == 2
    assert repo.get_result(second.id, 2).detections == ()


def test_missing_run(repo):
    assert repo.get_run(2**63 - 1) is None
    with pytest.raises(DetectionRunNotFoundError):
        repo.save_result(2**63 - 1, result())
    assert repo.list_frames(2**63 - 1) == []
    assert repo.list_detections(2**63 - 1) == []


@pytest.mark.parametrize("status", ["completed", "failed", "cancelled"])
def test_terminal_run_rejects_writes(repo, run, session, status):
    run.status = status
    session.flush()
    with pytest.raises(DetectionRepositoryError, match="terminal"):
        repo.save_result(run.id, result())
    assert repo.list_frames(run.id) == []


def test_running_run_accepts_writes(repo, run, session):
    run.status = "running"
    session.flush()
    assert repo.save_result(run.id, result()).id


@pytest.mark.parametrize("changes", [
    {"model_name": "other.pt"}, {"timestamp": 0.25},
    {"frame_width": 800}, {"frame_height": 500},
])
def test_run_result_consistency(repo, run, changes):
    with pytest.raises(DetectionRepositoryError):
        repo.save_result(run.id, result(**changes))
    assert repo.list_frames(run.id) == []


def test_nominal_fps_tolerance(repo, run):
    assert repo.save_result(run.id, result(timestamp=0.2000001)).id


@pytest.mark.parametrize("basis", ["pts", "provided"])
def test_non_nominal_timestamp_preserved(repo, video, basis):
    run = create_run(repo, video, timestamp_basis=basis)
    original = result(timestamp=0.223)
    repo.save_result(run.id, original)
    assert repo.get_result(run.id, 2) == original


def test_unknown_video_dimensions_allowed(repo, video, session):
    video.width = video.height = None
    session.flush()
    run = create_run(repo, video)
    assert repo.save_result(run.id, result()).id


@pytest.mark.parametrize("invalid", ["bounds", "geometry", "confidence", "class_name", "class_id", "type"])
def test_revalidates_result_boundary(repo, run, invalid):
    original = result()
    # Deliberately bypass frozen domain validation to verify repository defense.
    detection = original.detections[0]
    if invalid == "bounds":
        object.__setattr__(detection.bbox, "x2", 641)
    elif invalid == "geometry":
        object.__setattr__(detection.bbox, "x1", -1)
    elif invalid == "confidence":
        object.__setattr__(detection, "confidence", float("nan"))
    elif invalid == "class_name":
        object.__setattr__(detection, "class_name", "x" * 151)
    elif invalid == "class_id":
        object.__setattr__(detection, "class_id", 2**31)
    else:
        original = object()
    with pytest.raises(DetectionRepositoryError):
        repo.save_result(run.id, original)
    assert repo.list_frames(run.id) == []


def test_atomic_rollback_when_child_insert_fails(repo, run, session):
    # Force an actual database CHECK failure after the parent frame insertion.
    def corrupt_second_detection(mapper, connection, target):
        if target.detection_index == 1:
            target.confidence = -1

    event.listen(DetectionRecord, "before_insert", corrupt_second_detection)
    try:
        with pytest.raises(IntegrityError):
            repo.save_result(run.id, result())
    finally:
        event.remove(DetectionRecord, "before_insert", corrupt_second_detection)
    assert session.is_active
    assert repo.get_frame(run.id, 2) is None
    assert repo.list_detections(run.id) == []
    assert repo.get_run(run.id) is not None
    assert repo.save_result(run.id, result()).id
    assert len(repo.list_detections(run.id)) == 2


def test_transaction_owned_by_caller(repo, run, session):
    frame = repo.save_result(run.id, result())
    frame_id, run_id = frame.id, run.id
    # Another session must not see the uncommitted frame or run.
    with SessionLocal() as observer:
        assert DetectionRepository(observer).get_run(run_id) is None
        assert observer.get(DetectionFrame, frame_id) is None
    session.rollback()
    assert repo.get_run(run_id) is None
    assert session.get(DetectionFrame, frame_id) is None


def test_query_order_scope_ranges_and_paging(repo, video, run):
    other = create_run(repo, video)
    repo.save_result(other.id, result(2))
    for index in (4, 0, 1, 2, 3):
        repo.save_result(run.id, result(index, detections=() if index == 1 else result().detections))
    assert [f.frame_index for f in repo.list_frames(run.id)] == [0, 1, 2, 3, 4]
    assert [f.frame_index for f in repo.list_frames(run.id, start_frame=1, end_frame=3)] == [1, 2, 3]
    assert [f.frame_index for f in repo.list_frames(run.id, start_time=0.2, end_time=0.4,
                                                   end_frame=3)] == [2, 3]
    assert [f.frame_index for f in repo.list_frames(run.id, limit=2, offset=2)] == [2, 3]
    assert repo.list_frames(run.id, offset=100) == []
    assert [f.frame_index for f in repo.list_frames(other.id)] == [2]
    all_rows = repo.list_detections(run.id)
    assert [(d.frame.frame_index, d.detection_index) for d in all_rows] == [
        (idx, ordinal) for idx in (0, 2, 3, 4) for ordinal in (0, 1)]
    filtered = repo.list_detections(run.id, class_id=0, min_confidence=0.9, start_frame=2,
                                   end_time=0.3)
    assert [(d.frame.frame_index, d.class_id) for d in filtered] == [(2, 0), (3, 0)]
    assert [d.class_id for d in repo.list_detections(run.id, limit=2, offset=1)] == [1, 0]
    assert repo.list_detections(run.id, min_confidence=1) == []
    assert len(repo.list_detections(other.id)) == 2


@pytest.mark.parametrize("kwargs", [
    {"start_frame": -1}, {"start_frame": 4, "end_frame": 3},
    {"start_time": float("inf")}, {"start_time": 2, "end_time": 1},
    {"limit": 0}, {"offset": -1}, {"limit": True},
])
def test_invalid_query_filters(repo, run, kwargs):
    with pytest.raises(DetectionRepositoryError):
        repo.list_frames(run.id, **kwargs)
    with pytest.raises(DetectionRepositoryError):
        repo.list_detections(run.id, **kwargs)


@pytest.mark.parametrize("kwargs", [{"class_id": -1}, {"min_confidence": 1.1}, {"min_confidence": True}])
def test_invalid_detection_filters(repo, run, kwargs):
    with pytest.raises(DetectionRepositoryError):
        repo.list_detections(run.id, **kwargs)
