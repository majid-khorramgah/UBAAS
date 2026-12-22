"""Pure endpoint semantics, temporal censoring, gaps and edge cues."""
from dataclasses import FrozenInstanceError, replace
import pytest

from src.trajectory import (
    EndpointScope, EndpointPolicy, TrajectoryPointData, analyze_endpoints,
)

SCOPE=EndpointScope(100,80,10,10,0,10)


def point(frame,x=50,y=40,**kw):
    return TrajectoryPointData(**(dict(frame_number=frame,timestamp=frame/10,x=x,y=y,source="manual")|kw))


def analyze(points,**kw):
    return analyze_endpoints(points,**(dict(scope=SCOPE)|kw))


def test_empty():
    r=analyze([])
    assert r.point_count==0 and r.first_observation is None and r.last_observation is None
    assert r.fragments==r.gaps==()


def test_single_point_distinct_roles_not_crossing():
    p=point(5,0,0)
    r=analyze([p])
    assert r.first_observation.point==r.last_observation.point==p
    assert r.first_observation.role=="start" and r.last_observation.role=="end"
    assert r.first_observation.classification==r.last_observation.classification=="insufficient_evidence"
    assert r.first_observation.near_edges==("left","top")
    assert r.first_observation.candidate_edges==()
    assert r.fragments[0].observed_span_seconds==0


@pytest.mark.parametrize("a,b,edge",[
    ((2,40),(10,40),"left"),((98,40),(90,40),"right"),
    ((50,2),(50,10),"top"),((50,78),(50,70),"bottom"),
    ((5,40),(6,40),"left"),((50,4),(50,5),"top"),
])
def test_entry_candidate(a,b,edge):
    r=analyze([point(10,*a),point(11,*b)])
    assert r.first_observation.classification=="entry_candidate"
    assert r.first_observation.candidate_edges==(edge,)
    assert r.first_observation.neighbor_frame==11
    assert r.first_observation.point.frame_number==10


@pytest.mark.parametrize("a,b,edge",[
    ((10,40),(2,40),"left"),((90,40),(98,40),"right"),
    ((50,10),(50,2),"top"),((50,70),(50,78),"bottom"),
])
def test_exit_candidate(a,b,edge):
    r=analyze([point(10,*a),point(11,*b)])
    assert r.last_observation.classification=="exit_candidate"
    assert r.last_observation.candidate_edges==(edge,)


def test_corner_reports_both_edges_without_arbitrary_tie_break():
    r=analyze([point(10,1,1),point(11,10,10)])
    assert r.first_observation.near_edges==("left","top")
    assert r.first_observation.candidate_edges==("left","top")


def test_corner_near_two_candidate_one():
    r=analyze([point(10,1,1),point(11,10,1)])
    assert r.first_observation.near_edges==("left","top")
    assert r.first_observation.candidate_edges==("left",)


@pytest.mark.parametrize("a,b",[
    ((10,40),(20,40)),((2,40),(2,60)),((2,40),(1,40)),
    ((2,40),(2.5,40)),((2,40),(2,40)),
])
def test_no_entry_for_interior_parallel_outward_stationary_or_small_normal(a,b):
    r=analyze([point(10,*a),point(11,*b)])
    assert r.first_observation.classification=="observed_start"
    assert r.first_observation.candidate_edges==()


def test_policy_threshold_and_margin():
    p=(point(10,6,40),point(11,6.1,40))
    assert analyze(p).first_observation.classification=="observed_start"
    assert analyze(p,policy=EndpointPolicy(.1,0)).first_observation.classification=="entry_candidate"
    assert analyze([point(10,5,40),point(11,5,40)],policy=EndpointPolicy(.1,0)).first_observation.classification=="observed_start"


def test_video_boundaries_censored_even_with_edge_direction():
    r=analyze([point(0,0,40),point(1,10,40),point(98,90,40),point(99,99,40)])
    assert r.first_observation.classification==r.last_observation.classification=="video_censored"
    assert r.first_observation.at_video_boundary and r.last_observation.at_video_boundary
    assert r.first_observation.candidate_edges==r.last_observation.candidate_edges==()


def test_non_integer_video_duration_last_cfr_frame():
    scope=EndpointScope(100,80,10,1.05,0,1.05)
    r=analyze([point(9,90,40),point(10,99,40)],scope=scope)
    assert r.last_observation.at_video_boundary
    assert r.last_observation.classification=="video_censored"


def test_window_censors_outside_unqueried_even_if_point_not_on_window_boundary():
    r=analyze([point(10,1,40),point(11,99,40)],first_frame=2,last_frame=20)
    assert r.first_observation.window_limited and r.last_observation.window_limited
    assert r.first_observation.classification==r.last_observation.classification=="window_censored"
    assert r.first_observation.candidate_edges==r.last_observation.candidate_edges==()


def test_window_censors_only_requested_side():
    p=[point(10,1,40),point(11,99,40)]
    assert analyze(p,first_frame=2).last_observation.classification=="exit_candidate"
    assert analyze(p,last_frame=20).first_observation.classification=="entry_candidate"


def test_video_censor_takes_priority_over_window_end():
    r=analyze([point(98,90,40),point(99,99,40)],last_frame=99)
    assert r.last_observation.classification=="video_censored" and r.last_observation.window_limited


def test_track_boundary_flag_not_proof():
    scope=EndpointScope(100,80,10,10,1,1.1)
    r=analyze([point(10,1,40),point(11,99,40)],scope=scope)
    assert r.first_observation.at_track_boundary and r.last_observation.at_track_boundary
    assert r.first_observation.classification=="entry_candidate"
    assert r.last_observation.classification=="exit_candidate"


def test_fragment_breaks_internal_edges_not_candidates():
    p=[point(10,1,40),point(11,99,40),point(14,99,40),point(15,1,40),point(20,1,40)]
    r=analyze(p)
    assert r.point_count==5 and len(r.fragments)==3
    assert [f.point_count for f in r.fragments]==[2,2,1]
    assert [g.missing_frame_count for g in r.gaps]==[2,4]
    assert r.gaps[0].previous_frame==11 and r.gaps[0].next_frame==14
    assert r.gaps[0].elapsed_seconds==pytest.approx(.3)
    assert r.fragments[0].last.classification=="gap_boundary"
    assert r.fragments[1].first.classification=="gap_boundary"
    assert r.fragments[1].last.classification=="gap_boundary"
    assert r.fragments[2].first.classification=="gap_boundary"
    assert r.last_observation.classification=="insufficient_evidence"
    assert r.fragments[1].first.candidate_edges==()


def test_gap_singlepoints_no_direction_invented():
    r=analyze([point(10,1,40),point(20,99,40)])
    assert [f.point_count for f in r.fragments]==[1,1]
    assert r.first_observation.classification==r.last_observation.classification=="insufficient_evidence"
    assert r.fragments[0].last.classification==r.fragments[1].first.classification=="gap_boundary"


def test_source_provenance_and_immutability():
    p=point(10,1,40,source="research_box",box_revision_id=4)
    q=point(11,20,40,source="tracking_observation",observation_id=7,confidence=.5)
    r=analyze([p,q])
    assert r.first_observation.point is p and r.last_observation.point is q
    with pytest.raises(FrozenInstanceError):
        r.first_observation.classification="confirmed"


@pytest.mark.parametrize("kw",[
    {"edge_margin_fraction":-.1},{"edge_margin_fraction":.5},
    {"edge_margin_fraction":float("inf")},{"edge_margin_fraction":True},
    {"min_normal_displacement_px":-1},{"min_normal_displacement_px":float("nan")},
])
def test_invalid_policy(kw):
    with pytest.raises(ValueError):
        EndpointPolicy(**kw)


@pytest.mark.parametrize("kw",[
    {"width":0},{"height":True},{"fps":0},{"fps":float("nan")},{"duration":0},
    {"track_start":-1},{"track_end":11},{"track_start":5,"track_end":4},
])
def test_invalid_scope(kw):
    with pytest.raises(ValueError):
        EndpointScope(**(dict(width=100,height=80,fps=10,duration=10,track_start=0,track_end=10)|kw))


@pytest.mark.parametrize("points,kw",[
    ([point(10),point(10)],{}),([point(11),point(10)],{}),
    ([point(10,x=101)],{}),([point(10,timestamp=1.01)],{}),
    ([point(100)],{}),([point(10)],{"first_frame":11}),([point(10)],{"last_frame":9}),
    ([],{"first_frame":-1}),( [],{"first_frame":2,"last_frame":1}),
    ([point(1)],{"scope":EndpointScope(100,80,10,10,1,10)}),
])
def test_reject_invalid_points_window(points,kw):
    with pytest.raises(ValueError):
        analyze(points,**kw)


def test_types_even_for_empty():
    with pytest.raises(TypeError): analyze([None])
    with pytest.raises(TypeError): analyze([],scope=None)
    with pytest.raises(TypeError): analyze([],policy=None)
