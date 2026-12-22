"""PostgreSQL endpoint previews, source scope and snapshot provenance."""
from dataclasses import asdict, replace
import json

import pytest
from sqlalchemy import select, update, event

from src.database.connection import SessionLocal, engine
from src.database.models import Video, Track, Trajectory, TrajectoryPoint, ResearchBoundingBox, BoundingBoxRevision, TrackingObservationRecord
from src.services import (
    TrackService, BoundingBoxService, TrajectoryCalculationService, TrajectoryEndpointService,
    endpoints_from_report, EntityNotFoundError, ValidationError,
)
from src.trajectory import EndpointPolicy, MotionPolicy
from test_trajectory_calculation_service import geometry, box, approve
from test_track_subject_assignment import case, svc, key
from test_trajectory_models import stored, add_point
from test_reid_persistence import source
from test_research_track_management_integrity import snapshot_table


@pytest.fixture
def endpoints():
    return TrajectoryEndpointService(SessionLocal)


def test_research_box_entry_exit_and_no_writes(endpoints,geometry):
    t=geometry
    b0=box(t,1,(0,20,10,40))
    box(t,2,(20,20,30,40))
    box(t,3,(290,20,300,40))
    b3=box(t,4,(310,20,320,40))
    with SessionLocal.begin() as s:
        before={m.__name__:snapshot_table(s,m,m.id>0) for m in (
            ResearchBoundingBox,BoundingBoxRevision,Track,Trajectory,TrajectoryPoint)}
        ids=tuple(s.scalars(select(BoundingBoxRevision.id).where(
            BoundingBoxRevision.box_id.in_((b0.box_id,b3.box_id))).order_by(BoundingBoxRevision.id)))
    report=endpoints.preview_boxes(*key(t))
    a=report.analysis
    assert (a.scope.width,a.scope.height,a.scope.fps)==(320,240,25)
    assert a.point_count==4 and len(a.fragments)==1 and a.gaps==()
    assert a.first_observation.classification=="entry_candidate"
    assert a.last_observation.classification=="exit_candidate"
    assert a.first_observation.candidate_edges==("left",)
    assert a.last_observation.candidate_edges==("right",)
    assert (a.first_observation.point.box_revision_id,a.last_observation.point.box_revision_id)==ids
    assert report.source=="research_box"
    assert json.loads(json.dumps(asdict(report),allow_nan=False))["analysis"]["point_count"]==4
    with SessionLocal.begin() as s:
        assert before=={m.__name__:snapshot_table(s,m,m.id>0) for m in (
            ResearchBoundingBox,BoundingBoxRevision,Track,Trajectory,TrajectoryPoint)}


def test_deleted_box_gap_and_window(endpoints,geometry):
    t=geometry
    box(t,1,(0,20,10,40))
    b=box(t,2)
    box(t,3,(310,20,320,40))
    BoundingBoxService(SessionLocal).change(*key(t),b.box_id,operation="delete",
                                            expected_revision=b.revision,**approve())
    a=endpoints.preview_boxes(*key(t)).analysis
    assert len(a.fragments)==2 and a.gaps[0].missing_frame_count==1
    assert a.first_observation.classification==a.last_observation.classification=="insufficient_evidence"
    a2=endpoints.preview_boxes(*key(t),first_frame=1,last_frame=3).analysis
    assert a2.first_observation.classification==a2.last_observation.classification=="window_censored"
    with pytest.raises(ValidationError,match="limit"):
        endpoints.preview_boxes(*key(t),max_points=1)


def test_stored_path_manual_coordinates_and_inactive_gaps(endpoints,stored):
    t,tid=stored
    with SessionLocal.begin() as s:
        for i,x in enumerate((0,20,50,300,320),1):
            add_point(s,tid,frame_number=i,timestamp=i/25,x=x,y=40,is_active=i!=3)
    a=endpoints.analyze_stored(*key(t)).analysis
    assert a.point_count==4 and len(a.fragments)==2
    assert a.first_observation.point.x==0 and a.first_observation.classification=="entry_candidate"
    assert a.last_observation.point.x==320 and a.last_observation.classification=="exit_candidate"
    assert a.fragments[0].last.classification==a.fragments[1].first.classification=="gap_boundary"
    assert a.gaps[0].missing_frame_count==1


def test_raw_tracking_explicit_proposal_and_no_identity_link(endpoints,source):
    t=TrackService(SessionLocal).create(source["project_id"],source["video_id"],"T",0,.9)
    with SessionLocal.begin() as s:
        before=snapshot_table(s,TrackingObservationRecord,TrackingObservationRecord.run_id==source["run_id"])
    r=endpoints.preview_tracking(*key(t),run_id=source["run_id"],tracker_id=3,
                                 policy=EndpointPolicy(edge_margin_fraction=.1))
    a=r.analysis
    assert (r.source,r.run_id,r.tracker_id)==("tracking_observation",source["run_id"],3)
    assert a.point_count==2 and a.first_observation.point.frame_number==2
    assert a.last_observation.point.frame_number==3  # frame 4 lost/unobserved
    assert a.first_observation.classification=="entry_candidate"
    assert a.last_observation.classification=="observed_end"
    assert a.first_observation.point.observation_id is not None
    with SessionLocal.begin() as s:
        assert before==snapshot_table(s,TrackingObservationRecord,TrackingObservationRecord.run_id==source["run_id"])
        assert s.get(Track,t.track_id).subject_id is None
        assert s.scalar(select(Trajectory).where(Trajectory.track_id==t.track_id)) is None


def test_scope_and_invalid_metadata(endpoints,geometry,case):
    with pytest.raises(EntityNotFoundError):
        endpoints.preview_boxes(case["qid"],case["vid"],geometry.track_id)
    with pytest.raises(EntityNotFoundError):
        endpoints.preview_boxes(case["pid"],case["other"],geometry.track_id)
    with SessionLocal.begin() as s:
        s.get(Video,case["vid"]).fps=None
    with pytest.raises(ValidationError):
        endpoints.preview_boxes(*key(geometry))


def test_existing_calculation_report_uses_same_scope_after_metadata_changes(geometry):
    t=geometry
    box(t,1,(0,20,10,40))
    box(t,2,(20,20,30,40))
    report=TrajectoryCalculationService(SessionLocal).preview_boxes(*key(t))
    with SessionLocal.begin() as s:
        s.get(Video,t.video_id).width=800
    ep=endpoints_from_report(report)
    assert ep.analysis.scope.width==320
    assert ep.analysis.first_observation.classification=="entry_candidate"
    assert ep.track_revision==report.track_revision
    with pytest.raises(ValidationError,match="lacks"):
        endpoints_from_report(replace(report,scope=None))


def test_motion_policy_cannot_bridge_endpoint_gaps(geometry):
    box(geometry,1);box(geometry,4)
    report=TrajectoryCalculationService(SessionLocal).preview_boxes(*key(geometry),
                                                                    policy=MotionPolicy(max_frame_gap=5))
    assert report.segments[0].status!="gap"
    a=endpoints_from_report(report).analysis
    assert len(a.fragments)==2 and a.gaps[0].missing_frame_count==2


def test_empty_and_invalid_request(endpoints,geometry):
    assert endpoints.analyze_stored(*key(geometry)).analysis.first_observation is None
    with pytest.raises(ValidationError):
        endpoints.preview_boxes(*key(geometry),policy=None)
    with pytest.raises(ValidationError):
        endpoints.preview_boxes(*key(geometry),first_frame=-1)
    with pytest.raises(TypeError):
        endpoints_from_report(None)


def test_read_only_snapshot_no_second_transaction(endpoints,geometry):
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
        endpoints.preview_boxes(*key(geometry))
    finally:
        event.remove(engine,"after_cursor_execute",after_cursor)
    assert states==[("on","repeatable read")]
