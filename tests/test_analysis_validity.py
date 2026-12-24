from dataclasses import replace
import pytest
from src.analysis.validity import audit_report
from src.analysis.behaviour_frequency import analyze_frequency, Observation
from src.analysis.subject_summary import analyze_subjects
from src.analysis.spatial_comparison import compare_segments, Segment, Assignment
from src.analysis.temporal_distribution import analyze_temporal
from src.analysis.social_interaction import analyze_social, SocialClass
from src.analysis.research_plots import build_heatmap, SpatialPoint
from src.analysis.trajectory_summary import summarize_trajectory
from src.trajectory import EndpointScope, TrajectoryPointData
from src.datasets.manifest import DatasetManifest, SampleReference
H='a'*64
M=DatasetManifest(1,'audit',1,(SampleReference(1,1,H,1,1,(1,2),(1,2),1,1,1,5),))
O=Observation(1,1,H,0,10)
P=(SpatialPoint(1,1,0,10,10),)
T=(TrajectoryPointData(1,.1,10,10,'manual'),TrajectoryPointData(2,.2,13,14,'manual'))
K=dict(project_id=1,video_id=1,video_sha256=H,track_id=1,revision=1,scope=EndpointScope(320,240,10,30,0,29))
def reports():
    return (analyze_frequency(M,observations=(O,)),analyze_subjects(M),compare_segments(M,(Segment(1,'A',O),),(Assignment(M.samples[0].sample_id,1),)),analyze_temporal(M,edges=(0,5,10),observations=(O,)),analyze_social(M,(SocialClass(1,1,'SOCIAL'),)))
@pytest.mark.parametrize('i',range(5))
def test_recompute(i):
    r=reports()[i]; a=audit_report(r,manifest=M,expected_sha256=r.sha256)
    assert a.passed and a.report_sha256==a.recomputed_sha256 and not a.eligible_for_training
@pytest.mark.parametrize('i',range(5))
def test_wrong_manifest(i):
    assert not audit_report(reports()[i],manifest=replace(M,version=2)).passed

def test_frequency_tamper():
    r=replace(reports()[0],total_events=99)
    assert not audit_report(r,manifest=M).passed

def test_nonfinite():
    r=replace(reports()[0],total_duration=float('nan'))
    assert not audit_report(r,manifest=M).passed

def test_digest():
    assert not audit_report(reports()[0],manifest=M,expected_sha256='b'*64).passed

def test_missing(): assert not audit_report(reports()[0]).passed

def test_unsupported(): assert not audit_report(object()).passed

def heat(): return build_heatmap(P,project_id=1,video_id=1,video_sha256=H,width=100,height=100,columns=2,rows=2)
def test_heat(): assert audit_report(heat(),points=P).passed

def test_heat_tamper(): assert not audit_report(replace(heat(),counts=((0,1),(0,0))),points=P).passed

def test_heat_bounds(): assert not audit_report(heat(),points=(replace(P[0],x=100),)).passed

def test_trajectory(): assert audit_report(summarize_trajectory(T,**K),points=T,trajectory_settings=K).passed

def test_trajectory_tamper():
    r=summarize_trajectory(T,**K)
    assert not audit_report(replace(r,image=replace(r.image,unit='m')),points=T,trajectory_settings=K).passed

def test_trajectory_revision(): assert not audit_report(summarize_trajectory(T,**K),points=T,trajectory_settings=K|{'revision':2}).passed

def test_determinism():
    a=audit_report(reports()[0],manifest=M)
    assert a.sha256==audit_report(reports()[0],manifest=M).sha256 and b'not_assessed' in a.to_json()
