"""Phase 11.1: domain contracts and real PostgreSQL persistence."""
from dataclasses import FrozenInstanceError, replace

import pytest
from sqlalchemy import delete, inspect, select
from sqlalchemy.exc import IntegrityError

from src.database.connection import SessionLocal, engine
from src.database.models import (
    BoundingBoxRevision, Track, Trajectory, TrajectoryPoint, TrackingObservationRecord, Video,
)
from src.database.repositories import TrackRepository, TrajectoryRepository
from src.services import (
    BoundingBoxService, TrackEditService, TrackEditConflict, TrackIntervalConflict,
    TrackStateError, TrackService, UnifiedRevisionService,
)
from src.trajectory import TrajectoryPointData
from test_track_subject_assignment import case, svc, make, key, assign, detach
from test_track_split_merge import split
from test_unified_revision_service import topology_apply, unified, apply
from test_reid_persistence import source


def data(**kw):
    return TrajectoryPointData(**(dict(frame_number=25, timestamp=1., x=20., y=40., source="manual") | kw))


def video_args(**kw):
    return dict(fps=25., width=320, height=240, duration=10., track_start=0., track_end=10.) | kw


def test_point_value_and_bounds():
    p = data(x=320, y=240)
    assert p.validate_in_video(**video_args()) is p
    with pytest.raises(FrozenInstanceError):
        p.x = 2


@pytest.mark.parametrize("kw", [
    {"frame_number": True}, {"frame_number": -1}, {"frame_number": 2**63}, {"frame_number": 1.5},
    {"timestamp": -1}, {"timestamp": float("nan")}, {"timestamp": float("inf")},
    {"x": -1}, {"x": float("nan")}, {"y": float("inf")}, {"x": True},
    {"source": "unknown"}, {"confidence": 0.5}, {"observation_id": 1},
    {"source": "tracking_observation"}, {"source": "tracking_observation", "observation_id": 0},
    {"source": "tracking_observation", "observation_id": 1, "confidence": 1.1},
    {"source": "tracking_observation", "observation_id": 1, "box_revision_id": 2},
    {"source": "research_box"}, {"source": "research_box", "box_revision_id": 1, "confidence": .5},
])
def test_reject_invalid_values(kw):
    with pytest.raises(ValueError):
        data(**kw)


@pytest.mark.parametrize("point,meta", [
    (data(timestamp=1.1), {}), (data(x=320.01), {}), (data(y=241), {}),
    (data(), {"fps": 0}), (data(), {"fps": None}), (data(), {"width": 0}),
    (data(), {"duration": 1, "track_end": 1}), (data(), {"track_start": 2}),
    (data(), {"track_end": .9}), (data(), {"track_end": 11}), (data(), {"height": True}),
])
def test_reject_out_of_video_scope(point, meta):
    with pytest.raises(ValueError):
        point.validate_in_video(**video_args(**meta))


def test_source_contract():
    assert data(source="research_box", box_revision_id=1).confidence is None
    assert data(source="tracking_observation", observation_id=1, confidence=0).confidence == 0
    assert data(source="tracking_observation", observation_id=1, confidence=1).confidence == 1


@pytest.fixture
def stored(case,svc):
    track=make(svc,case)
    with SessionLocal.begin() as s:
        v=s.get(Video,case["vid"])
        v.fps,v.width,v.height=25,320,240
        trajectory=Trajectory(track_id=track.track_id)
        s.add(trajectory)
        s.flush()
        tid=trajectory.id
    return track,tid


def add_point(s,tid,**kw):
    p=TrajectoryPoint(**(dict(trajectory_id=tid,frame_number=25,timestamp=1.,x=20.,y=40.,source="manual") | kw))
    s.add(p)
    s.flush()
    return p


def test_schema_metadata():
    i=inspect(engine)
    assert {"trajectories","trajectory_points"} <= set(i.get_table_names())
    assert "uq_trajectory_track" in {r["name"] for r in i.get_unique_constraints("trajectories")}
    assert "uq_trajectory_point_frame" in {r["name"] for r in i.get_unique_constraints("trajectory_points")}
    assert {"fk_trajectory_point_observation","fk_trajectory_point_box_revision"} <= {
        r["name"] for r in i.get_foreign_keys("trajectory_points")}


def test_round_trip_order_scope_and_current_subject(stored,case,svc):
    t,tid=stored
    with SessionLocal.begin() as s:
        for frame in (50,0,25):
            add_point(s,tid,frame_number=frame,timestamp=frame/25,is_active=frame!=25)
    t=assign(svc,t,case["a"])
    with SessionLocal.begin() as s:
        repo=TrajectoryRepository(s)
        row=repo.get_for_track(*key(t))
        assert row.id==tid and row.coordinate_system=="image_pixel" and row.revision==1
        assert row.track.subject_id==case["a"]
        assert [p.frame_number for p in row.points]==[0,25,50]
        assert [p.frame_number for p in repo.list_points(*key(t))]==[0,50]
        assert [p.frame_number for p in repo.list_points(*key(t),include_inactive=True,limit=1)]==[0]
        assert [p.frame_number for p in repo.list_points(*key(t),include_inactive=True,after_frame=0)]==[25,50]
        assert repo.get_for_track(case["qid"],case["vid"],t.track_id) is None
        assert repo.list_points(case["pid"],case["other"],t.track_id)==[]
        assert row.points[0].revision==1 and row.points[0].created_at is not None
    t=detach(svc,t)
    with SessionLocal.begin() as s:
        row=TrajectoryRepository(s).get_for_track(*key(t))
        assert row.track.subject_id is None and len(row.points)==3


@pytest.mark.parametrize("kw", [{"limit":0},{"limit":10001},{"after_frame":-2},{"include_inactive":1},{"limit":True}])
def test_invalid_pagination(stored,kw):
    t,_=stored
    with SessionLocal.begin() as s, pytest.raises(ValueError):
        TrajectoryRepository(s).list_points(*key(t),**kw)


@pytest.mark.parametrize("kw", [
    {"frame_number":-1},{"revision":0},{"timestamp":float("nan")},{"timestamp":-1},
    {"x":float("inf")},{"y":-1},{"x":float("nan")},{"source":"unknown"},
    {"confidence":.4},{"source":"research_box"},{"source":"tracking_observation"},
    {"source":"tracking_observation","observation_id":1,"confidence":float("nan")},
])
def test_database_constraints(stored,kw):
    _,tid=stored
    with pytest.raises(IntegrityError), SessionLocal.begin() as s:
        add_point(s,tid,**kw)


def test_uniqueness_including_inactive(stored):
    t,tid=stored
    with SessionLocal.begin() as s:
        add_point(s,tid,is_active=False)
    with pytest.raises(IntegrityError), SessionLocal.begin() as s:
        add_point(s,tid)
    with pytest.raises(IntegrityError), SessionLocal.begin() as s:
        s.add(Trajectory(track_id=t.track_id))


@pytest.mark.parametrize("kw", [{"coordinate_system":"metres"},{"revision":0},{"track_id":-1}])
def test_parent_constraints(case,svc,kw):
    t=make(svc,case)
    with pytest.raises(IntegrityError), SessionLocal.begin() as s:
        s.add(Trajectory(**(dict(track_id=t.track_id)|kw)))


def test_orphan_evidence_rejected_at_commit(stored):
    _,tid=stored
    with pytest.raises(IntegrityError), SessionLocal.begin() as s:
        add_point(s,tid,source="tracking_observation",observation_id=-1)


def test_scoped_validation(stored,case):
    t,_=stored
    with SessionLocal.begin() as s:
        repo=TrajectoryRepository(s)
        p=data()
        assert repo.validate_point(*key(t),p) is p
        with pytest.raises(ValueError):
            repo.validate_point(case["qid"],t.video_id,t.track_id,p)


def test_box_revision_provenance(stored,case,svc):
    t,tid=stored
    box=BoundingBoxService(SessionLocal).create(*key(t),frame_number=25,coordinates=(10,20,30,60),
        confirmed=True,reviewer_id="R",reason="test")
    with SessionLocal.begin() as s:
        bid=s.scalar(select(BoundingBoxRevision.id).where(BoundingBoxRevision.box_id==box.box_id))
        repo=TrajectoryRepository(s)
        p=data(source="research_box",box_revision_id=bid)
        assert repo.validate_point(*key(t),p)==p
        with pytest.raises(ValueError):
            repo.validate_point(*key(t),replace(p,frame_number=26,timestamp=26/25))
        add_point(s,tid,source="research_box",box_revision_id=bid)
    with pytest.raises(IntegrityError), SessionLocal.begin() as s:
        s.execute(delete(BoundingBoxRevision).where(BoundingBoxRevision.id==bid))


def test_observation_provenance_and_cascade(source):
    t=TrackService(SessionLocal).create(source["project_id"],source["video_id"],"T",0,.9)
    with SessionLocal.begin() as s:
        obs=s.scalar(select(TrackingObservationRecord).where(
            TrackingObservationRecord.run_id==source["run_id"],
            TrackingObservationRecord.tracker_id==1,TrackingObservationRecord.x1.is_not(None)))
        oid=obs.id
        p=data(frame_number=0,timestamp=0,x=20,y=30,source="tracking_observation",observation_id=oid)
        repo=TrajectoryRepository(s)
        assert repo.validate_point(*key(t),p)==p
        with pytest.raises(ValueError):
            repo.validate_point(*key(t),replace(p,frame_number=1,timestamp=1/25))
        row=Trajectory(track_id=t.track_id)
        s.add(row); s.flush()
        add_point(s,row.id,frame_number=0,timestamp=0,source=p.source,observation_id=oid)
    with pytest.raises(IntegrityError), SessionLocal.begin() as s:
        s.execute(delete(TrackingObservationRecord).where(TrackingObservationRecord.id==oid))
    # source fixture deletes whole project, including both source and reference.


def test_guards_interval_archive_and_split(stored,svc):
    t,tid=stored
    with SessionLocal.begin() as s:
        add_point(s,tid,is_active=False)
    with pytest.raises(TrackIntervalConflict):
        svc.update(*key(t),expected_revision=t.revision,start_time=2)
    with pytest.raises(TrackEditConflict):
        split(TrackEditService(SessionLocal),t)
    a=svc.archive(*key(t),expected_revision=t.revision,reason="retain trajectory")
    assert not a.is_active
    with SessionLocal.begin() as s:
        assert s.get(Trajectory,tid).points[0].is_active is False


def test_legacy_delete_guard(case):
    with SessionLocal.begin() as s:
        t=TrackRepository(s).create(case["vid"],"legacy",0,10)
        s.add(Trajectory(track_id=t.id))
        tid=t.id
    with pytest.raises(ValueError), SessionLocal.begin() as s:
        TrackRepository(s).delete(tid)


def test_lifecycle_create_undo_blocked(stored):
    t,_=stored
    with pytest.raises(TrackStateError):
        apply(UnifiedRevisionService(SessionLocal), t, "lifecycle")


def test_topology_undo_blocked(case,svc,unified):
    t=make(svc,case)
    result=split(TrackEditService(SessionLocal),t)
    with SessionLocal.begin() as s:
        s.add(Trajectory(track_id=result.results[0].track_id))
    with pytest.raises(TrackEditConflict):
        topology_apply(unified,svc,result)


def test_lifecycle_interval_undo_excludes_point(case,svc,unified):
    t=svc.create(case["pid"],case["vid"],"SHORT",0,2)
    extended=svc.update(*key(t),expected_revision=t.revision,end_time=10)
    with SessionLocal.begin() as s:
        row=Trajectory(track_id=t.track_id)
        s.add(row); s.flush()
        add_point(s,row.id,frame_number=100,timestamp=4)
    with pytest.raises(TrackStateError):
        apply(unified,extended,"lifecycle")
    assert svc.get(*key(t)).end_time==10


def test_box_source_other_track_rejected(stored,case,svc):
    t,_=stored
    another=make(svc,case,"OTHER")
    box=BoundingBoxService(SessionLocal).create(*key(another),frame_number=25,
        coordinates=(10,20,30,60),confirmed=True,reviewer_id="R",reason="test")
    with SessionLocal.begin() as s:
        bid=s.scalar(select(BoundingBoxRevision.id).where(BoundingBoxRevision.box_id==box.box_id))
        with pytest.raises(ValueError):
            TrajectoryRepository(s).validate_point(*key(t),data(source="research_box",box_revision_id=bid))


def test_unobserved_source_rejected(source):
    t=TrackService(SessionLocal).create(source["project_id"],source["video_id"],"T",0,.9)
    with SessionLocal.begin() as s:
        from src.database.models import DetectionFrame
        obs,frame=s.execute(select(TrackingObservationRecord,DetectionFrame)
            .join(DetectionFrame,TrackingObservationRecord.detection_frame_id==DetectionFrame.id)
            .where(TrackingObservationRecord.run_id==source["run_id"],
                   TrackingObservationRecord.x1.is_(None)).limit(1)).one()
        with pytest.raises(ValueError):
            TrajectoryRepository(s).validate_point(*key(t),
                data(frame_number=frame.frame_index,timestamp=frame.timestamp_seconds,
                     source="tracking_observation",observation_id=obs.id))


def test_track_cascade_removes_trajectory_and_points(stored):
    t,tid=stored
    with SessionLocal.begin() as s:
        pid=add_point(s,tid).id
    with SessionLocal.begin() as s:
        s.execute(delete(Track).where(Track.id==t.track_id))
    with SessionLocal.begin() as s:
        assert s.get(Trajectory,tid) is None and s.get(TrajectoryPoint,pid) is None
