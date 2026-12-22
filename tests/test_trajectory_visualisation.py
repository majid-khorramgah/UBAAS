"""Pure multi-track scene, gap-safe planning, image transforms and selection."""
from dataclasses import replace,FrozenInstanceError
import pytest
from src.trajectory import TrajectoryPointData,EndpointScope,MotionPolicy,calculate_motion
from src.services.trajectory_calculation_service import TrajectoryCalculationReport
from src.trajectory.visualisation import (
    build_scene,plan_overlay,OverlayOptions,fit_viewport,hit_test,MAX_TRACKS,
)


def report(tid=1,coords=((1,2,40),(2,20,40),(4,80,40),(5,99,40)),**kw):
    scope=EndpointScope(100,80,10,10,0,10)
    p=tuple(TrajectoryPointData(f,f/10,x,y,"manual") for f,x,y in coords)
    return TrajectoryCalculationReport(**(dict(project_id=1,video_id=1,track_id=tid,track_revision=1,
        source="stored",run_id=None,tracker_id=None,first_frame=0,last_frame=None,policy=MotionPolicy(),
        points=p,segments=calculate_motion(p),scope=scope,subject_id=100+tid,track_code=f"T{tid}")|kw))


def test_scene_determinism_and_no_false_connections():
    a,b=report(),report(2)
    s=build_scene([b,a]); assert s==build_scene([a,b])
    assert [t.track_id for t in s.tracks]==[1,2]
    assert len({t.color for t in s.tracks})==2
    assert "Subject 101" in s.tracks[0].label
    assert [[p.frame_number for p in f] for f in s.tracks[0].fragments]==[[1,2],[4,5]]
    assert [e.classification for e in s.tracks[0].endpoints]==["entry_candidate","gap_boundary","gap_boundary","exit_candidate"]
    with pytest.raises(FrozenInstanceError): s.width=10


def test_raw_preview_subject_unconfirmed():
    t=build_scene([report(source="tracking_observation",run_id=5,tracker_id=0)]).tracks[0]
    assert t.subject_id is None and "proposal 5/0" in t.label and "Subject unconfirmed" in t.label


@pytest.mark.parametrize("changes",[
    {"project_id":2},{"video_id":2},{"scope":EndpointScope(200,80,10,10,0,10)},
    {"scope":EndpointScope(100,80,20,10,0,10)},{"scope":None},{"first_frame":1},
    {"last_frame":5},{"source":"unknown"},{"subject_id":False},{"run_id":1},
])
def test_reject_incompatible_scene(changes):
    with pytest.raises(ValueError): build_scene([report(),report(2,**changes)])


def test_duplicate_and_max_tracks():
    with pytest.raises(ValueError): build_scene([report(),report()])
    with pytest.raises(ValueError): build_scene([])
    with pytest.raises(ValueError): build_scene([report(i+1) for i in range(MAX_TRACKS+1)])
    with pytest.raises(TypeError): build_scene([None])


def test_scene_colors_distinct():
    scene=build_scene([report(i+1) for i in range(MAX_TRACKS)])
    assert len({t.color for t in scene.tracks})==MAX_TRACKS


def test_selected_single_multiple():
    scene=build_scene([report(),report(2)])
    multi=plan_overlay(scene,options=OverlayOptions(selected_track_id=1))
    assert [t.track.track_id for t in multi]==[2,1] and multi[-1].selected
    single=plan_overlay(scene,options=OverlayOptions(mode="single",selected_track_id=2))
    assert len(single)==1 and single[0].track.track_id==2


@pytest.mark.parametrize("kw",[{"mode":"bad"},{"mode":"single"},{"selected_track_id":True},{"show_paths":1}])
def test_invalid_options(kw):
    with pytest.raises(ValueError): OverlayOptions(**kw)


def test_unknown_selected_id():
    with pytest.raises(ValueError):
        plan_overlay(build_scene([report()]),options=OverlayOptions(selected_track_id=9))


def test_prefix_no_future_points_cues_or_gap_mark():
    scene=build_scene([report()])
    assert plan_overlay(scene,current_frame=0)[0].latest is None
    d=plan_overlay(scene,current_frame=1)[0]
    assert d.latest.frame_number==1 and d.arrows==()
    assert [e.classification for e in d.endpoint_marks]==["observed_start"]
    d=plan_overlay(scene,current_frame=2)[0]
    assert [e.classification for e in d.endpoint_marks]==["entry_candidate"]
    assert d.arrows[0][1].frame_number==2
    d=plan_overlay(scene,current_frame=4)[0]
    assert [e.classification for e in d.endpoint_marks]==["entry_candidate","gap_boundary","gap_boundary"]
    assert all(p.frame_number<=4 for f in d.fragments for p in f)
    d=plan_overlay(scene,current_frame=5)[0]
    assert d.endpoint_marks[-1].classification=="exit_candidate"


def test_display_toggles_and_stationary_arrow():
    scene=build_scene([report(coords=((1,1,1),(2,1,1),(4,2,2),(5,2,2)))])
    assert plan_overlay(scene)[0].arrows==()
    d=plan_overlay(scene,options=OverlayOptions(show_endpoints=False,show_gaps=False,show_directions=False))[0]
    assert d.endpoint_marks==d.arrows==()
    assert len(d.fragments)==2


@pytest.mark.parametrize("f",[-1,True,100])
def test_invalid_current_frame(f):
    with pytest.raises(ValueError): plan_overlay(build_scene([report()]),current_frame=f)


@pytest.mark.parametrize("dims,expected",[
    ((100,50,200,200),(0,50,200,100,2)),
    ((100,100,300,200),(50,0,200,200,2)),
    ((100,50,100,50),(0,0,100,50,1)),
])
def test_aspect_fit(dims,expected):
    v=fit_viewport(*dims)
    assert (v.x,v.y,v.width,v.height,v.scale)==expected
    assert v.unmap(*v.map(10,20))==pytest.approx((10,20))


@pytest.mark.parametrize("dims",[(0,50,200,200),(100,50,0,200),(100,50,200,float("nan"))])
def test_bad_viewport(dims):
    with pytest.raises(ValueError): fit_viewport(*dims)


def test_hit_test_gap_and_letterbox_and_topmost():
    scene=build_scene([report(),report(2)])
    v=fit_viewport(100,80,200,200)
    d=plan_overlay(scene)
    assert hit_test(d,v,*v.map(10,40))==2
    assert hit_test(d,v,*v.map(50,40)) is None
    assert hit_test(d,v,1,1) is None
    options=OverlayOptions(selected_track_id=1)
    assert hit_test(plan_overlay(scene,options=options),v,*v.map(10,40),options=options)==1
    assert hit_test(d,v,*v.map(10,40),options=OverlayOptions(show_paths=False,show_points=False)) is None


def test_empty_track_scene():
    s=build_scene([report(coords=())])
    d=plan_overlay(s)[0]
    assert d.fragments==d.endpoint_marks==d.arrows==() and d.latest is None
