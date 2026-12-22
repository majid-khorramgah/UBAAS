"""Actual PostgreSQL multi-track source scope and single read-only snapshot."""
import pytest
from sqlalchemy import event,select
from src.database.connection import SessionLocal,engine
from src.database.models import Track,Trajectory,TrajectoryPoint,Video
from src.services import TrajectoryVisualisationService,VisualTrackRequest,ValidationError,EntityNotFoundError,TrackService
from test_track_subject_assignment import case,svc,make,key,assign
from test_trajectory_models import stored,add_point
from test_trajectory_calculation_service import geometry,box
from test_reid_persistence import source
from test_research_track_management_integrity import snapshot_table


@pytest.fixture
def visual(): return TrajectoryVisualisationService(SessionLocal)


def test_multiple_same_snapshot_and_identity(visual,stored,case,svc):
    t,tid=stored
    t=assign(svc,t,case["a"])
    second=make(svc,case,"T2")
    box(second,1);box(second,2,(20,20,40,60))
    with SessionLocal.begin() as s:
        add_point(s,tid,frame_number=1,timestamp=1/25)
        before={m.__name__:snapshot_table(s,m,m.id>0) for m in (Track,Trajectory,TrajectoryPoint)}
    states=[]
    def after(conn,cursor,statement,parameters,context,executemany):
        if statement=="SET TRANSACTION READ ONLY": states.append(statement)
    event.listen(engine,"after_cursor_execute",after)
    try:
        scene=visual.load_scene(case["pid"],case["vid"],[VisualTrackRequest(t.track_id),VisualTrackRequest(second.track_id,"research_box")])
    finally: event.remove(engine,"after_cursor_execute",after)
    assert len(states)==1 and len(scene.tracks)==2
    first=next(x for x in scene.tracks if x.track_id==t.track_id)
    assert first.subject_id==case["a"] and first.track_code==t.track_code
    assert len(first.points)==1
    assert next(x for x in scene.tracks if x.track_id==second.track_id).source=="research_box"
    with SessionLocal.begin() as s:
        assert before=={m.__name__:snapshot_table(s,m,m.id>0) for m in (Track,Trajectory,TrajectoryPoint)}


def test_scope_and_duplicates(visual,geometry,case):
    request=VisualTrackRequest(geometry.track_id,"research_box")
    with pytest.raises(EntityNotFoundError): visual.load_scene(case["qid"],case["vid"],[request])
    with pytest.raises(EntityNotFoundError): visual.load_scene(case["pid"],case["other"],[request])
    with pytest.raises(ValidationError): visual.load_scene(case["pid"],case["vid"],[request,request])
    with pytest.raises(ValidationError): visual.load_scene(case["pid"],case["vid"],[])


def test_raw_proposal(visual,source):
    t=TrackService(SessionLocal).create(source["project_id"],source["video_id"],"T",0,.9)
    scene=visual.load_scene(t.project_id,t.video_id,[VisualTrackRequest(t.track_id,"tracking_observation",source["run_id"],3)])
    item=scene.tracks[0]
    assert len(item.points)==2 and item.subject_id is None and "unconfirmed" in item.label


@pytest.mark.parametrize("kwargs",[{"track_id":True},{"source":"bad"},{"source":"tracking_observation"},
                                   {"source":"stored","run_id":1}])
def test_request_validation(kwargs):
    with pytest.raises(ValueError): VisualTrackRequest(**(dict(track_id=1)|kwargs))


def test_window_limit(visual,geometry):
    box(geometry,1);box(geometry,2)
    r=VisualTrackRequest(geometry.track_id,"research_box")
    with pytest.raises(ValidationError,match="limit"):
        visual.load_scene(geometry.project_id,geometry.video_id,[r],max_points_per_track=1)
    s=visual.load_scene(geometry.project_id,geometry.video_id,[r],first_frame=2,last_frame=2)
    assert len(s.tracks[0].points)==1
