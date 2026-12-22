"""Pure trajectory numerical contracts."""
from dataclasses import FrozenInstanceError
from math import sqrt

import pytest

from src.trajectory import (
    centre_point, point_from_box, TrajectoryPointData, MotionPolicy, motion_between, calculate_motion,
)


def point(frame=0,x=10.,y=10.,time=None):
    return TrajectoryPointData(frame,frame/25 if time is None else time,x,y,"manual")


@pytest.mark.parametrize("coords,expected",[
    ((0,0,20,40),(10,20)), ((1,2,4,7),(2.5,4.5)), ((10,20,100,200),(55,110)),
    ((0,0,320,240),(160,120)), ((1e308,1e308,1.5e308,1.6e308),(1.25e308,1.3e308)),
])
def test_centre(coords,expected):
    assert centre_point(*coords)==pytest.approx(expected)


@pytest.mark.parametrize("coords",[
    (-1,0,5,5),(0,-1,5,5),(5,0,5,5),(5,0,4,5),(0,5,5,5),(0,5,5,4),
    (0,0,float("inf"),5),(0,0,5,float("nan")),(True,0,5,5),(0,0,"5",5),(0,0,None,5),
])
def test_invalid_box(coords):
    with pytest.raises(ValueError):
        centre_point(*coords)


@pytest.mark.parametrize("kw",[
    {"width":4,"height":10},{"width":10,"height":4},{"width":10},
    {"height":10},{"width":0,"height":10},{"width":10,"height":True}
])
def test_invalid_bounds(kw):
    with pytest.raises(ValueError):
        centre_point(0,0,5,5,**kw)


def test_source_point():
    p=point_from_box(frame_number=25,timestamp=1,coordinates=[2,4,6,8],
                     source="tracking_observation",observation_id=10,confidence=.5,width=10,height=10)
    assert (p.x,p.y,p.observation_id,p.confidence,p.source)==(4,6,10,.5,"tracking_observation")
    b=point_from_box(frame_number=25,timestamp=1,coordinates=(2,4,6,8),source="research_box",box_revision_id=2)
    assert b.box_revision_id==2 and b.confidence is None


@pytest.mark.parametrize("kw",[
    {"source":"manual"},{"source":"research_box"},{"coordinates":[0,1,2]},
    {"confidence":2},{"observation_id":None},{"frame_number":-1},{"timestamp":float("inf")}
])
def test_invalid_box_point(kw):
    with pytest.raises(ValueError):
        point_from_box(**(dict(frame_number=0,timestamp=0,coordinates=(0,0,2,2),
                                  source="tracking_observation",observation_id=1)|kw))


@pytest.mark.parametrize("dx,dy,angle",[
    (1,0,0),(1,1,45),(0,1,90),(-1,1,135),(-1,0,180),(-1,-1,225),(0,-1,270),(1,-1,315)
])
def test_direction_octants(dx,dy,angle):
    m=motion_between(point(),point(1,10+dx,10+dy))
    assert m.direction_degrees==pytest.approx(angle)
    assert m.dx_pixels==dx and m.dy_pixels==dy
    assert m.distance_pixels==pytest.approx(sqrt(dx*dx+dy*dy))
    assert m.speed_pixels_per_second==pytest.approx(m.distance_pixels*25)
    assert m.unit_dx**2+m.unit_dy**2==pytest.approx(1)
    assert m.status=="moving"


def test_stationary_and_threshold():
    m=motion_between(point(),point(1))
    assert m.status=="stationary" and m.direction_degrees is None and m.speed_pixels_per_second==0
    assert m.unit_dx is None and m.unit_dy is None
    small=motion_between(point(),point(1,10.5),policy=MotionPolicy(stationary_threshold_px=.5))
    assert small.status=="stationary" and small.distance_pixels==.5 and small.speed_pixels_per_second==12.5
    with pytest.raises(FrozenInstanceError):
        small.status="moving"


def test_gap_and_explicit_sparse_policy():
    p,q=point(),point(3,13)
    gap=motion_between(p,q)
    assert gap.status=="gap" and gap.frame_gap==3 and gap.elapsed_seconds==.12
    assert all(getattr(gap,f) is None for f in ("dx_pixels","dy_pixels","distance_pixels",
                                                  "speed_pixels_per_second","direction_degrees","unit_dx","unit_dy"))
    m=motion_between(p,q,policy=MotionPolicy(max_frame_gap=3))
    assert m.distance_pixels==3 and m.speed_pixels_per_second==25 and m.direction_degrees==0


@pytest.mark.parametrize("kw",[
    {"max_frame_gap":0},{"max_frame_gap":True},{"max_frame_gap":1.5},
    {"stationary_threshold_px":-1},{"stationary_threshold_px":float("nan")},
    {"stationary_threshold_px":float("inf")},{"stationary_threshold_px":True},
])
def test_invalid_motion_policy(kw):
    with pytest.raises(ValueError):
        MotionPolicy(**kw)


@pytest.mark.parametrize("points",[
    [point(),point()],[point(2),point(1)],[point(),point(1,time=0)],
    [point(1),point(2,time=.01)],
])
def test_invalid_order(points):
    with pytest.raises(ValueError):
        calculate_motion(points)


def test_sequence_edge_cases():
    assert calculate_motion([])==()
    assert calculate_motion([point()])==()
    assert [m.status for m in calculate_motion([point(),point(1,11),point(4,15),point(5,15)])]==["moving","gap","stationary"]
    with pytest.raises(TypeError):
        calculate_motion([None])
    with pytest.raises(TypeError):
        calculate_motion([],policy=None)
    with pytest.raises(TypeError):
        motion_between(point(),None)


def test_nonfinite_motion_result():
    with pytest.raises(ValueError):
        motion_between(point(0,0,0,time=0),point(1,1e308,1e308,time=1e-300))


def test_tiny_negative_angle_normalized():
    m=motion_between(point(0,0,1e-300),point(1,1,0))
    assert 0<=m.direction_degrees<360
