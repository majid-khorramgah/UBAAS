"""PostgreSQL constraints and ORM relationships for raw detection storage.

Requires the configured test/development database migrated to Alembic head.
Every test-created row is rolled back; no research media is touched.
"""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import delete, inspect, select
from sqlalchemy.exc import IntegrityError

from src.database.connection import SessionLocal, engine
from src.database.models import DetectionFrame, DetectionRecord, DetectionRun, Project, Video


@pytest.fixture
def session():
    with SessionLocal() as db:
        try:
            yield db
        finally:
            db.rollback()


@pytest.fixture
def video(session):
    project = Project(name="Temporary detection schema test")
    video = Video(project=project, filename="synthetic-test.mp4", file_path="test-only.mp4",
                  width=640, height=480, fps=10, duration=5)
    session.add(project)
    session.flush()
    return video


def make_run(video_id, **overrides):
    values = dict(video_id=video_id, backend="ultralytics", model_name="yolo11n.pt",
                  model_version="model-test-v1", weights_sha256="a" * 64,
                  source_sha256="b" * 64, configuration={"classes": [0], "confidence": 0.25},
                  environment={"device": "cpu"}, timestamp_basis="nominal_fps")
    values.update(overrides)
    return DetectionRun(**values)


def make_frame(run_id, **overrides):
    values = dict(run_id=run_id, frame_index=2, timestamp_seconds=0.2,
                  frame_width=640, frame_height=480, processing_time_ms=5.0)
    values.update(overrides)
    return DetectionFrame(**values)


def make_detection(frame_id, **overrides):
    values = dict(frame_id=frame_id, detection_index=0, class_id=0, class_name="person",
                  confidence=0.9, x1=1.5, y1=2.5, x2=30.5, y2=100.5)
    values.update(overrides)
    return DetectionRecord(**values)


@pytest.fixture
def run(session, video):
    result = make_run(video.id)
    session.add(result)
    session.flush()
    return result


@pytest.fixture
def frame(session, run):
    result = make_frame(run.id)
    session.add(result)
    session.flush()
    return result


def assert_rejected(session, row):
    # Savepoint isolates the expected error; outer fixture rolls everything back.
    with pytest.raises(IntegrityError):
        with session.begin_nested():
            session.add(row)
            session.flush()


def test_tables_and_required_indexes_exist():
    inspector = inspect(engine)
    assert {"detection_runs", "detection_frames", "detections"} <= set(inspector.get_table_names())
    assert "ix_detection_runs_video_id" in {i["name"] for i in inspector.get_indexes("detection_runs")}
    assert "ix_detection_frames_run_timestamp" in {i["name"] for i in inspector.get_indexes("detection_frames")}
    assert "uq_detection_frame_run_index" in {i["name"] for i in inspector.get_unique_constraints("detection_frames")}
    assert "uq_detection_frame_ordinal" in {i["name"] for i in inspector.get_unique_constraints("detections")}


def test_data_round_trip_and_relationships(session, video, run, frame):
    first = make_detection(frame.id, detection_index=1)
    second = make_detection(frame.id, detection_index=0, confidence=0.95)
    session.add_all([first, second])
    session.flush()
    session.expire_all()
    saved = session.get(DetectionRun, run.id)
    assert saved.video.id == video.id
    assert saved.video.project.id == video.project.id
    assert saved.configuration == {"classes": [0], "confidence": 0.25}
    assert saved.environment == {"device": "cpu"}
    assert saved.weights_sha256 == "a" * 64
    assert saved.model_version == "model-test-v1"
    assert saved.status == "pending"
    assert saved.created_at.tzinfo is not None
    assert saved.frames[0].timestamp_seconds == pytest.approx(0.2)
    assert [d.detection_index for d in saved.frames[0].detections] == [0, 1]
    result = saved.frames[0].detections[0]
    assert (result.x1, result.y1, result.x2, result.y2) == (1.5, 2.5, 30.5, 100.5)
    assert result.confidence == pytest.approx(0.95)


def test_processed_empty_frame_and_absent_frame_distinct(session, run, frame):
    session.expire_all()
    result = session.get(DetectionFrame, frame.id)
    assert result.detections == []
    assert session.scalar(select(DetectionFrame).where(
        DetectionFrame.run_id == run.id, DetectionFrame.frame_index == 3)) is None


def test_repeat_run_can_store_same_frame_index(session, video, run, frame):
    other = make_run(video.id, model_version="comparison-v2")
    session.add(other)
    session.flush()
    second_frame = make_frame(other.id, frame_index=frame.frame_index)
    session.add(second_frame)
    session.flush()
    assert second_frame.id != frame.id
    assert len(session.scalars(select(DetectionRun).where(DetectionRun.video_id == video.id)).all()) == 2


def test_duplicate_frame_in_same_run_rejected(session, run, frame):
    assert_rejected(session, make_frame(run.id, frame_index=frame.frame_index))


def test_duplicate_detection_ordinal_rejected(session, frame):
    session.add(make_detection(frame.id))
    session.flush()
    assert_rejected(session, make_detection(frame.id))


@pytest.mark.parametrize("overrides", [
    {"model_name": ""}, {"model_version": " "}, {"backend": " "},
    {"status": "approved"}, {"timestamp_basis": "unknown"},
    {"weights_sha256": "g" * 64}, {"source_sha256": "123"},
    {"configuration": []}, {"environment": "cpu"},
    {"finished_at": datetime(2026, 1, 1, tzinfo=timezone.utc)},
])
def test_invalid_run_metadata_rejected(session, video, overrides):
    assert_rejected(session, make_run(video.id, **overrides))


def test_backwards_run_time_rejected(session, video):
    now = datetime.now(timezone.utc)
    assert_rejected(session, make_run(video.id, started_at=now, finished_at=now-timedelta(seconds=1)))


@pytest.mark.parametrize("overrides", [
    {"frame_index": -1}, {"timestamp_seconds": -0.1},
    {"timestamp_seconds": float("nan")}, {"timestamp_seconds": float("inf")},
    {"processing_time_ms": -1}, {"processing_time_ms": float("nan")},
    {"processing_time_ms": float("inf")}, {"frame_width": 0}, {"frame_height": -1},
])
def test_invalid_frame_rejected(session, run, overrides):
    assert_rejected(session, make_frame(run.id, **overrides))


@pytest.mark.parametrize("overrides", [
    {"detection_index": -1}, {"class_id": -1}, {"class_name": " "},
    {"confidence": -0.1}, {"confidence": 1.1}, {"confidence": float("nan")},
    {"confidence": float("inf")}, {"x1": -1}, {"y1": -1}, {"x2": 1.5},
    {"y2": 1.0}, {"x2": float("inf")}, {"y2": float("nan")}, {"x1": float("nan")},
])
def test_invalid_detection_rejected(session, frame, overrides):
    assert_rejected(session, make_detection(frame.id, **overrides))


def test_missing_parents_rejected(session):
    assert_rejected(session, make_run(-1))
    assert_rejected(session, make_frame(-1))
    assert_rejected(session, make_detection(-1))


def test_video_deletion_cascades_through_detection_tables(session, video, run, frame):
    detection = make_detection(frame.id)
    session.add(detection)
    session.flush()
    ids = video.id, run.id, frame.id, detection.id
    # Core DELETE tests database FK behavior without relying on ORM cascade.
    session.execute(delete(Video).where(Video.id == video.id))
    for model, record_id in zip((DetectionRun, DetectionFrame, DetectionRecord), ids[1:], strict=True):
        assert session.scalar(select(model.id).where(model.id == record_id)) is None
    assert session.scalar(select(Project.id).where(Project.id == video.project_id)) is not None
