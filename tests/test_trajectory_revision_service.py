"""Integration tests against PostgreSQL; recovery writes compensating revisions."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import pytest
from sqlalchemy import select
from src.database.connection import SessionLocal
from src.database.models import TrajectoryPointRevision, TrajectoryPoint, Trajectory
from src.services import (
    TrajectoryRevisionService, ValidationError, EntityNotFoundError,
    TrajectoryCalculationService, BoundingBoxService, TrackService,
)
from test_trajectory_point_editing import editor, add, change, history
from test_trajectory_calculation_service import geometry, box, approve
from test_track_subject_assignment import case, svc, key
from test_trajectory_models import data, stored, add_point


@pytest.fixture
def revisions():
    return TrajectoryRevisionService(SessionLocal)


def recover(revisions, t, target, **kw):
    preview = revisions.preview(*key(t), target_revision=target)
    return revisions.recover(*key(t), **(dict(target_revision=target,
        expected_track_revision=preview.track_revision,
        expected_trajectory_revision=preview.trajectory_revision, **approve()) | kw))


def test_history_preview_and_recovery(editor, revisions, geometry):
    t = geometry
    a = add(editor,t)
    b = change(editor,t,a,"move",coordinates=(30,50))
    c = add(editor,t,data(frame_number=26,timestamp=26/25,x=50))
    h = revisions.history(*key(t))
    assert h.earliest_revision == 0
    assert [r.operation for r in h.entries] == ["create","move","create"]
    p = revisions.preview(*key(t),target_revision=1)
    assert p.target_points == a.points
    assert len(p.changes)==2
    assert editor.read(*key(t)).trajectory_revision==3
    r = recover(revisions,t,1)
    assert r.trajectory_revision==4 and r.track_revision==c.track_revision+1
    assert len(r.points)==2
    assert editor.read(*key(t)).points[0].data==a.points[0].data
    assert len(editor.read(*key(t)).points)==1
    h = revisions.history(*key(t))
    assert h.entries[-1].recovered_from_revision==1
    assert len(h.entries[-1].changes)==2
    assert h.entries[-1].reviewer_id=="R"
    r2 = recover(revisions,t,3)
    assert r2.trajectory_revision==5
    assert [p.data.x for p in editor.read(*key(t)).points]==[30,50]
    assert len(revisions.history(*key(t)).entries)==5


def test_recover_zero_retains_reserved_point(editor,revisions,geometry):
    a=add(editor,geometry)
    r=recover(revisions,geometry,0)
    assert r.points[0].point_id==a.points[0].point_id
    assert not r.points[0].is_active
    assert editor.read(*key(geometry)).points==()
    assert len(editor.read(*key(geometry),include_deleted=True).points)==1
    with pytest.raises(ValidationError,match="reserved"): add(editor,geometry)
    assert recover(revisions,geometry,1).points[0].is_active


def test_deleted_state_recovery(editor,revisions,geometry):
    a=add(editor,geometry)
    b=change(editor,geometry,a,"delete")
    c=change(editor,geometry,b,"restore")
    r=recover(revisions,geometry,2)
    assert not r.points[0].is_active
    assert r.points[0].revision==c.points[0].revision+1


@pytest.mark.parametrize("target",[-1,True,2,None,1.0])
def test_bad_target(editor,revisions,geometry,target):
    add(editor,geometry)
    with pytest.raises(ValidationError): revisions.preview(*key(geometry),target_revision=target)


@pytest.mark.parametrize("kw",[{"confirmed":False},{"reviewer_id":""},{"reason":""},
                          {"expected_track_revision":99},{"expected_trajectory_revision":0}])
def test_recovery_rejects_bad_request(editor,revisions,geometry,kw):
    a=add(editor,geometry)
    with pytest.raises(ValidationError): recover(revisions,geometry,0,**kw)
    assert editor.read(*key(geometry))==a
    assert len(history(a.points[0].point_id))==1


def test_noop(editor,revisions,geometry):
    a=add(editor,geometry)
    with pytest.raises(ValidationError,match="would not change"): recover(revisions,geometry,1)
    assert editor.read(*key(geometry))==a


def test_legacy_baseline(editor,revisions,stored):
    t,tid=stored
    with SessionLocal.begin() as s: add_point(s,tid)
    h=revisions.history(*key(t))
    assert h.earliest_revision==1 and h.entries==()
    a=editor.read(*key(t))
    change(editor,t,a,"move",coordinates=(30,50))
    h=revisions.history(*key(t))
    assert h.earliest_revision==1
    with pytest.raises(ValidationError): revisions.preview(*key(t),target_revision=0)
    assert recover(revisions,t,1).points[0].data==a.points[0].data


def test_scope_and_absence(editor,revisions,geometry,case):
    with pytest.raises(EntityNotFoundError): revisions.history(*key(geometry))
    add(editor,geometry)
    with pytest.raises(EntityNotFoundError): revisions.history(case["qid"],case["vid"],geometry.track_id)


def test_archive(editor,revisions,geometry):
    a=add(editor,geometry)
    TrackService(SessionLocal).archive(*key(geometry),expected_revision=a.track_revision,reason="archived")
    assert revisions.history(*key(geometry)).trajectory_revision==1
    with pytest.raises(ValidationError,match="archived"): recover(revisions,geometry,0)


def test_corrupt_snapshot_rejected(editor,revisions,geometry):
    a=add(editor,geometry)
    with SessionLocal.begin() as s:
        row=s.get(TrajectoryPoint,a.points[0].point_id)
        row.x=99
    with pytest.raises(ValidationError,match="Inconsistent"): revisions.history(*key(geometry))


def test_missing_revision_rejected(editor,revisions,geometry):
    a=add(editor,geometry)
    change(editor,geometry,a,"move",coordinates=(30,50))
    with SessionLocal.begin() as s:
        row=s.scalar(select(TrajectoryPointRevision).where(
            TrajectoryPointRevision.point_id==a.points[0].point_id,
            TrajectoryPointRevision.point_revision==2))
        s.delete(row)
    with pytest.raises(ValidationError,match="Inconsistent"): revisions.history(*key(geometry))


def test_historical_box(editor,revisions,geometry):
    t=geometry
    b=box(t,25)
    p=TrajectoryCalculationService(SessionLocal).preview_boxes(*key(t)).points[0]
    a=add(editor,t,p)
    change(editor,t,a,"move",coordinates=(10,20))
    BoundingBoxService(SessionLocal).change(*key(t),b.box_id,operation="correct",
        expected_revision=b.revision,coordinates=(30,40,50,60),**approve())
    assert recover(revisions,t,1).points[0].data==p
    assert TrajectoryCalculationService(SessionLocal).preview_boxes(*key(t)).points[0]!=p
    assert revisions.history(*key(t)).entries[-1].operation=="recover"


def test_concurrent_recovery(editor,revisions,geometry):
    a=add(editor,geometry)
    def attempt(_):
        try:
            revisions.recover(*key(geometry),target_revision=0,
                expected_track_revision=a.track_revision,expected_trajectory_revision=1,**approve())
            return True
        except ValidationError:
            return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(attempt,range(2)))==[False,True]
    assert revisions.history(*key(geometry)).trajectory_revision==2


def test_preview_is_readonly(editor,revisions,geometry):
    a=add(editor,geometry)
    before=history(a.points[0].point_id)
    revisions.preview(*key(geometry),target_revision=0)
    assert editor.read(*key(geometry))==a
    assert len(history(a.points[0].point_id))==len(before)
