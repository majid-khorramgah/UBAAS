"""Approved point edits against real PostgreSQL, including immutable evidence."""
from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import select
from src.database.connection import SessionLocal
from src.database.models import TrajectoryPointRevision, TrajectoryPoint, Track, BoundingBoxRevision
from src.services import TrackService, TrajectoryPointEditService, ValidationError, EntityNotFoundError, TrajectoryCalculationService, BoundingBoxService
from test_trajectory_calculation_service import geometry, box, approve
from test_track_subject_assignment import case, svc, key, make
from test_trajectory_models import data, stored, add_point


@pytest.fixture
def editor():
    return TrajectoryPointEditService(SessionLocal)


def add(editor, t, p=None, **kw):
    snap = editor.read(*key(t))
    return editor.add_point(*key(t), **(dict(point=p or data(), expected_track_revision=snap.track_revision,
        expected_trajectory_revision=snap.trajectory_revision, **approve()) | kw))


def change(editor, t, snap, op, **kw):
    p = snap.points[0]
    return editor.change_point(*key(t), p.point_id, **(dict(operation=op,
        expected_track_revision=snap.track_revision, expected_trajectory_revision=snap.trajectory_revision,
        expected_point_revision=p.revision, **approve()) | kw))


def history(point_id):
    with SessionLocal() as s:
        return list(s.scalars(select(TrajectoryPointRevision).where(
            TrajectoryPointRevision.point_id == point_id).order_by(TrajectoryPointRevision.point_revision)))


def test_lifecycle(editor, geometry):
    t = geometry
    assert editor.read(*key(t)).trajectory_revision == 0
    a = add(editor, t)
    b = change(editor, t, a, "move", coordinates=(60, 80))
    c = change(editor, t, b, "delete")
    assert editor.read(*key(t)).points == ()
    assert editor.read(*key(t), include_deleted=True) == c
    with pytest.raises(ValidationError, match="reserved"):
        add(editor, t)
    d = change(editor, t, c, "restore")
    assert d.points[0].data.x == 60 and d.points[0].is_active
    assert d.trajectory_revision == 4 and d.points[0].revision == 4
    assert d.track_revision == a.track_revision + 3
    h = history(d.points[0].point_id)
    assert [r.operation for r in h] == ["create", "move", "delete", "restore"]
    assert h[0].before is None
    assert all(x.after == y.before for x, y in zip(h, h[1:]))
    assert all(r.reviewer_id == "R" for r in h)


@pytest.mark.parametrize("kw", [{"confirmed":False},{"reviewer_id":""},{"reason":""},
    {"expected_track_revision":99},{"expected_trajectory_revision":1}])
def test_bad_create(editor, geometry, kw):
    with pytest.raises(ValidationError): add(editor, geometry, **kw)
    assert editor.read(*key(geometry)).trajectory_revision == 0


@pytest.mark.parametrize("p", [data(x=321), data(y=241), data(timestamp=1.1),
    data(frame_number=99999, timestamp=99999/25)])
def test_bad_geometry(editor, geometry, p):
    with pytest.raises(ValidationError): add(editor, geometry, p)
    assert editor.read(*key(geometry)).points == ()


@pytest.mark.parametrize("kw", [{"expected_point_revision":2},{"expected_track_revision":99},
    {"expected_trajectory_revision":0},{"coordinates":(321,1)},{"coordinates":(True,1)},
    {"coordinates":(20,40)},{"coordinates":None},{"confirmed":False},{"operation":"restore"}])
def test_bad_change(editor, geometry, kw):
    a = add(editor, geometry)
    args = {"coordinates":(30,40)} | kw
    op = args.pop("operation", "move")
    with pytest.raises(ValidationError): change(editor, geometry, a, op, **args)
    assert editor.read(*key(geometry)) == a
    assert len(history(a.points[0].point_id)) == 1


def test_scopes(editor, geometry, case, svc):
    a = add(editor, geometry)
    other = make(svc, case, "other")
    with pytest.raises(EntityNotFoundError): editor.read(case["qid"], case["vid"], geometry.track_id)
    snap = editor.read(*key(other))
    with pytest.raises(EntityNotFoundError):
        editor.change_point(*key(other), a.points[0].point_id, operation="delete",
            expected_track_revision=snap.track_revision, expected_trajectory_revision=0,
            expected_point_revision=1, **approve())


def test_box_provenance(editor, geometry):
    b = box(geometry, 25)
    calc = TrajectoryCalculationService(SessionLocal)
    p = calc.preview_boxes(*key(geometry)).points[0]
    with pytest.raises(ValidationError, match="differs"): add(editor, geometry, replace(p, x=p.x+1))
    a = add(editor, geometry, p)
    moved = change(editor, geometry, a, "move", coordinates=(10,20))
    assert moved.points[0].data.source == "manual" and moved.points[0].data.box_revision_id is None
    assert history(a.points[0].point_id)[1].box_revision_id == p.box_revision_id
    assert calc.preview_boxes(*key(geometry)).points[0] == p
    assert calc.analyze_stored(*key(geometry)).points == (moved.points[0].data,)


def test_stale_box(editor, geometry):
    b = box(geometry, 25)
    p = TrajectoryCalculationService(SessionLocal).preview_boxes(*key(geometry)).points[0]
    BoundingBoxService(SessionLocal).change(*key(geometry), b.box_id, operation="correct",
        expected_revision=b.revision, coordinates=(30,40,50,60), **approve())
    with pytest.raises(ValidationError, match="current"): add(editor, geometry, p)


def test_legacy_point(editor, stored):
    t, tid = stored
    with SessionLocal.begin() as s: pid = add_point(s, tid).id
    a = editor.read(*key(t))
    b = change(editor, t, a, "delete")
    h = history(pid)
    assert len(h) == 1 and h[0].before["revision"] == 1 and h[0].point_revision == 2


def test_concurrent_writer(editor, geometry):
    initial = editor.read(*key(geometry))
    def attempt():
        try:
            editor.add_point(*key(geometry), point=data(), expected_track_revision=initial.track_revision,
                expected_trajectory_revision=0, **approve())
            return True
        except ValidationError:
            return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: attempt(), range(2))) == [False, True]
    assert len(editor.read(*key(geometry)).points) == 1


def test_archive_rejected(editor, geometry):
    TrackService(SessionLocal).archive(*key(geometry), expected_revision=geometry.revision, reason="archive")
    with pytest.raises(ValidationError, match="archived"): add(editor, geometry)


from test_reid_persistence import source
from test_research_track_management_integrity import snapshot_table
from src.database.models import TrackingObservationRecord


def test_raw_evidence(editor, source):
    t = TrackService(SessionLocal).create(source["project_id"], source["video_id"], "T", 0, .9)
    calc = TrajectoryCalculationService(SessionLocal)
    p = calc.preview_tracking(*key(t), run_id=source["run_id"], tracker_id=3).points[0]
    with SessionLocal.begin() as s:
        before = snapshot_table(s, TrackingObservationRecord, TrackingObservationRecord.run_id==source["run_id"])
    with pytest.raises(ValidationError,match="differs"):
        add(editor, t, replace(p, confidence=.9))
    a = add(editor, t, p)
    b = change(editor, t, a, "move", coordinates=(10,20))
    assert b.points[0].data.observation_id is None
    assert history(a.points[0].point_id)[1].observation_id == p.observation_id
    with SessionLocal.begin() as s:
        assert snapshot_table(s, TrackingObservationRecord, TrackingObservationRecord.run_id==source["run_id"]) == before
        assert s.get(Track,t.track_id).subject_id is None
