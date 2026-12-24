from dataclasses import replace
import pytest
from src.analysis.trajectory_summary import summarize_trajectory, ContactReview
from src.trajectory import TrajectoryPointData, EndpointScope
from test_trajectory_calibration import specification

def p(f,x,y=50): return TrajectoryPointData(f,f/10,x,y,'manual')
def run(points=(),**kw):
    return summarize_trajectory(points,**(dict(project_id=1,video_id=1,video_sha256='a'*64,track_id=1,revision=1,scope=EndpointScope(320,240,10,30,0,29))|kw))

def test_empty(): assert run().image.distance is None

def test_single(): assert run((p(1,10),)).observation_span==0

def test_distance():
    r=run((p(1,10),p(2,13,54),p(3,16,58)))
    assert r.image.distance==10
    assert r.image.mean_speed==pytest.approx(50)
    assert r.image.straightness==1

def test_gap():
    r=run((p(1,10),p(2,20),p(5,100)))
    assert r.image.distance==10 and r.image.displacement is None
    assert len(r.endpoints.gaps)==1

def test_stationary():
    r=run((p(1,10),p(2,10)))
    assert r.image.distance==0 and r.image.direction_degrees is None

def test_entry(): assert run((p(1,1),p(2,20))).endpoints.first_observation.classification=='entry_candidate'
def test_censored(): assert run((p(0,1),p(1,20))).endpoints.first_observation.classification=='video_censored'
def test_exit(): assert run((p(1,300),p(2,319))).endpoints.last_observation.classification=='exit_candidate'
def test_window(): assert run((p(1,1),p(2,20)),first_frame=1).endpoints.first_observation.classification=='window_censored'
def test_order():
    with pytest.raises(ValueError): run((p(2,10),p(1,20)))
def test_bounds():
    with pytest.raises(ValueError): run((p(1,321),))
def test_hash():
    assert run((p(1,10),)).sha256==run((p(1,10),)).sha256
    assert run((p(1,10),)).sha256!=run((p(1,11),)).sha256

def metric_inputs():
    pts=(p(1,10),p(2,20),p(3,30))
    return pts,ContactReview(1,1,run(pts).source_sha256,'R','review',True,((1,10,50),(2,20,50),(3,30,50)))
def test_metric():
    pts,r=metric_inputs(); result=run(pts,calibration=specification(),review=r)
    assert result.metric.distance==pytest.approx(2)
    assert result.metric.mean_speed==pytest.approx(10)
    assert result.calibration_sha256==specification().fingerprint

def test_missing_contact():
    pts,r=metric_inputs(); result=run(pts,calibration=specification(),review=replace(r,contacts=(r.contacts[0],r.contacts[2])))
    assert result.metric.distance is None

def test_stale():
    pts,r=metric_inputs()
    with pytest.raises(ValueError): run(pts,calibration=specification(),review=replace(r,revision=2))
def test_unconfirmed():
    pts,r=metric_inputs()
    with pytest.raises(ValueError): run(pts,calibration=specification(),review=replace(r,confirmed=False))
def test_calibration_scope():
    pts,r=metric_inputs()
    with pytest.raises(ValueError): run(pts,calibration=specification(video_id=2),review=r)
def test_no_review():
    with pytest.raises(ValueError): run(calibration=specification())
def test_duplicate_contact():
    pts,r=metric_inputs()
    with pytest.raises(ValueError): run(pts,calibration=specification(),review=replace(r,contacts=(r.contacts[0],r.contacts[0])))
def test_outside_hull():
    pts,r=metric_inputs(); result=run(pts,calibration=specification(),review=replace(r,contacts=((1,310,50),(2,20,50),(3,30,50))))
    assert result.metric.measured_pairs==1 and result.metric.displacement is None
