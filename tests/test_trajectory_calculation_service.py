"""Real PostgreSQL integration, source evidence and read-only previews."""
from dataclasses import asdict, FrozenInstanceError
import json

import pytest
from sqlalchemy import select, update, func, event
from sqlalchemy.exc import DBAPIError

from src.database.connection import SessionLocal, engine
from src.database.models import (
    Video, Track, Trajectory, TrajectoryPoint, ResearchBoundingBox, BoundingBoxRevision,
    DetectionRun, DetectionFrame, TrackingRun, TrackingObservationRecord,
)
from src.services import (
    TrackService, BoundingBoxService, TrajectoryCalculationService, ValidationError, EntityNotFoundError,
)
from src.trajectory import MotionPolicy
from test_track_subject_assignment import case, svc, make, key
from test_trajectory_models import stored, add_point
from test_reid_persistence import source
from test_research_track_management_integrity import snapshot_table


@pytest.fixture
def calc():
    return TrajectoryCalculationService(SessionLocal)


@pytest.fixture
def geometry(case,svc):
    t=make(svc,case)
    with SessionLocal.begin() as s:
        v=s.get(Video,case["vid"]); v.width,v.height,v.fps=320,240,25
    return t


def approve():
    return dict(confirmed=True,reviewer_id="R",reason="synthetic test")


def box(t,frame,coords=(10,20,30,60)):
    return BoundingBoxService(SessionLocal).create(*key(t),frame_number=frame,
                                                   coordinates=coords,**approve())


def test_box_centres_and_direction(calc,geometry):
    t=geometry
    b0=box(t,0)
    b1=box(t,1,(13,24,33,64))
    box(t,3,(20,30,40,70))
    with SessionLocal.begin() as s:
        before={m.__name__:snapshot_table(s,m, m.id>0) for m in (
            ResearchBoundingBox,BoundingBoxRevision,Trajectory,TrajectoryPoint,Track)}
        expected_ids=tuple(s.scalars(select(BoundingBoxRevision.id).where(
            BoundingBoxRevision.box_id.in_((b0.box_id,b1.box_id))).order_by(BoundingBoxRevision.id)))
    report=calc.preview_boxes(*key(t))
    assert [p.frame_number for p in report.points]==[0,1,3]
    assert [(p.x,p.y) for p in report.points]==[(20,40),(23,44),(30,50)]
    assert tuple(p.box_revision_id for p in report.points[:2])==expected_ids
    assert report.source=="research_box" and report.run_id is None
    assert report.segments[0].distance_pixels==5 and report.segments[0].speed_pixels_per_second==125
    assert report.segments[0].direction_degrees==pytest.approx(53.1301023542)
    assert report.segments[1].status=="gap"
    assert json.loads(json.dumps(asdict(report),allow_nan=False))["track_id"]==t.track_id
    with pytest.raises(FrozenInstanceError):
        report.source="changed"
    with SessionLocal.begin() as s:
        after={m.__name__:snapshot_table(s,m,m.id>0) for m in (
            ResearchBoundingBox,BoundingBoxRevision,Trajectory,TrajectoryPoint,Track)}
    assert before==after


def test_corrected_and_deleted_boxes(calc,geometry):
    t=geometry
    b=box(t,0)
    old=calc.preview_boxes(*key(t)).points[0]
    service=BoundingBoxService(SessionLocal)
    b=service.change(*key(t),b.box_id,operation="correct",expected_revision=b.revision,
                     coordinates=(20,30,40,70),**approve())
    new=calc.preview_boxes(*key(t)).points[0]
    assert new.box_revision_id!=old.box_revision_id and (new.x,new.y)==(30,50)
    b=service.change(*key(t),b.box_id,operation="delete",expected_revision=b.revision,**approve())
    assert calc.preview_boxes(*key(t)).points==()
    service.change(*key(t),b.box_id,operation="restore",expected_revision=b.revision,**approve())
    assert calc.preview_boxes(*key(t)).points[0].box_revision_id!=new.box_revision_id


def test_box_window_limit_and_empty(calc,geometry):
    t=geometry
    assert calc.preview_boxes(*key(t)).segments==()
    for i in range(3): box(t,i)
    assert [p.frame_number for p in calc.preview_boxes(*key(t),first_frame=1,last_frame=2).points]==[1,2]
    with pytest.raises(ValidationError,match="limit"):
        calc.preview_boxes(*key(t),max_points=2)
    assert len(calc.preview_boxes(*key(t),max_points=3).points)==3


@pytest.mark.parametrize("kw",[
    {"first_frame":-1},{"last_frame":-1},{"first_frame":2,"last_frame":1},
    {"max_points":0},{"max_points":10001},{"max_points":True},{"policy":None}
])
def test_invalid_request(calc,geometry,kw):
    with pytest.raises(ValidationError):
        calc.preview_boxes(*key(geometry),**kw)


def test_scope_and_invalid_metadata(calc,geometry,case):
    with pytest.raises(EntityNotFoundError):
        calc.preview_boxes(case["qid"],case["vid"],geometry.track_id)
    with pytest.raises(EntityNotFoundError):
        calc.preview_boxes(case["pid"],case["other"],geometry.track_id)
    with SessionLocal.begin() as s:
        s.get(Video,case["vid"]).fps=None
    with pytest.raises(ValidationError,match="metadata"):
        calc.preview_boxes(*key(geometry))


def test_corrupt_box_revision_detected(calc,geometry):
    b=box(geometry,0)
    with SessionLocal.begin() as s:
        s.execute(update(ResearchBoundingBox).where(ResearchBoundingBox.id==b.box_id).values(x1=11))
    with pytest.raises(ValidationError,match="revision"):
        calc.preview_boxes(*key(geometry))


def test_missing_box_revision_detected(calc,geometry):
    b=box(geometry,0)
    with SessionLocal.begin() as s:
        s.get(ResearchBoundingBox,b.box_id).revision=99
    with pytest.raises(ValidationError,match="revision"):
        calc.preview_boxes(*key(geometry))


def test_tracking_preview_scoped_proposal_and_preserves_evidence(calc,source):
    svc=TrackService(SessionLocal)
    t=svc.create(source["project_id"],source["video_id"],"T",0,.9)
    with SessionLocal.begin() as s:
        before=snapshot_table(s,TrackingObservationRecord,TrackingObservationRecord.run_id==source["run_id"])
    r=calc.preview_tracking(*key(t),run_id=source["run_id"],tracker_id=3)
    assert (r.run_id,r.tracker_id,r.source)==(source["run_id"],3,"tracking_observation")
    assert [p.frame_number for p in r.points]==[2,3]  # lost/unobserved frame 4 excluded
    assert [(p.x,p.y) for p in r.points]==[(22,30),(23,30)]
    assert r.segments[0].direction_degrees==0
    assert all(p.source=="tracking_observation" and p.observation_id and p.confidence is None for p in r.points)
    with SessionLocal.begin() as s:
        assert snapshot_table(s,TrackingObservationRecord,TrackingObservationRecord.run_id==source["run_id"])==before
        assert s.scalar(select(func.count()).select_from(Trajectory).where(Trajectory.track_id==t.track_id))==0
        assert s.get(Track,t.track_id).subject_id is None


def test_tracking_preview_explicit_scope_and_window(calc,source,geometry):
    t=TrackService(SessionLocal).create(source["project_id"],source["video_id"],"T",.12,.9)
    r=calc.preview_tracking(*key(t),run_id=source["run_id"],tracker_id=3)
    assert [p.frame_number for p in r.points]==[3]
    with pytest.raises(EntityNotFoundError):
        calc.preview_tracking(*key(geometry),run_id=source["run_id"],tracker_id=3)
    with pytest.raises(EntityNotFoundError):
        calc.preview_tracking(*key(t),run_id=source["run_id"],tracker_id=999)
    with pytest.raises(ValidationError):
        calc.preview_tracking(*key(t),run_id=True,tracker_id=3)


def test_tracking_timestamp_basis(calc,source):
    t=TrackService(SessionLocal).create(source["project_id"],source["video_id"],"T",0,.9)
    with SessionLocal.begin() as s:
        s.get(DetectionRun,source["detection_run_id"]).timestamp_basis="pts"
    with pytest.raises(ValidationError,match="nominal"):
        calc.preview_tracking(*key(t),run_id=source["run_id"],tracker_id=3)


def test_tracking_wrong_frame_dimensions(calc,source):
    t=TrackService(SessionLocal).create(source["project_id"],source["video_id"],"T",0,.9)
    with SessionLocal.begin() as s:
        s.execute(update(DetectionFrame).where(DetectionFrame.run_id==source["detection_run_id"]).values(frame_width=321))
    with pytest.raises(ValidationError,match="dimensions"):
        calc.preview_tracking(*key(t),run_id=source["run_id"],tracker_id=3)


def test_stored_points_inactive_not_recomputed(calc,stored):
    t,tid=stored
    with SessionLocal.begin() as s:
        for i in range(4):
            add_point(s,tid,frame_number=i,timestamp=i/25,x=50+i*2,y=30,is_active=i!=2)
    r=calc.analyze_stored(*key(t))
    assert [p.frame_number for p in r.points]==[0,1,3]
    assert [p.x for p in r.points]==[50,52,56]
    assert [m.status for m in r.segments]==["moving","gap"]
    assert calc.analyze_stored(*key(t),policy=MotionPolicy(max_frame_gap=2)).segments[-1].distance_pixels==4


def test_stored_invalid_geometry_rejected(calc,stored):
    t,tid=stored
    with SessionLocal.begin() as s:
        add_point(s,tid,x=1000)
    with pytest.raises(ValidationError,match="outside original image"):
        calc.analyze_stored(*key(t))


def test_stored_missing_trajectory(calc,geometry):
    assert calc.analyze_stored(*key(geometry)).points==()


def test_read_only_transaction(calc,geometry):
    states=[]
    def after_cursor(conn,cursor,statement,parameters,context,executemany):
        if statement=="SET TRANSACTION READ ONLY":
            raw=conn.connection.cursor()
            try:
                raw.execute("SHOW transaction_read_only"); ro=raw.fetchone()[0]
                raw.execute("SHOW transaction_isolation"); iso=raw.fetchone()[0]
                states.append((ro,iso))
            finally:
                raw.close()
    event.listen(engine,"after_cursor_execute",after_cursor)
    try:
        calc.preview_boxes(*key(geometry))
    finally:
        event.remove(engine,"after_cursor_execute",after_cursor)
    assert states==[("on","repeatable read")]
