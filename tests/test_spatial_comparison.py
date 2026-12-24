from dataclasses import replace
import pytest
from src.datasets.manifest import DatasetManifest, SampleReference
from src.analysis.behaviour_frequency import Observation
from src.analysis.spatial_comparison import Segment, Assignment, compare_segments

H='a'*64
S=SampleReference(1,1,H,1,1,(1,2),(1,2),1,1,0,10)
A=Segment(1,'Park',Observation(1,1,H,0,20))
B=Segment(2,'Street',Observation(1,1,H,20,60))
def m(*ss): return DatasetManifest(1,'research',1,ss or (S,))
def a(s=S,i=1): return Assignment(s.sample_id,i)
def test_rates_and_empty():
    r=compare_segments(m(),(A,B),(a(),))
    x,y=r.segments
    assert x.events_per_hour==180 and x.unique_subjects==2
    assert x.statistics.net_subject_duration==20
    assert y.events_per_hour==0 and y.statistics is None and y.class_counts==((1,1,0),)
def test_unassigned():
    r=compare_segments(m(),(A,B),())
    assert r.unassigned_event_ids==(1,)
def test_order():
    assert compare_segments(m(),(A,B),(a(),)).sha256==compare_segments(m(),(B,A),(a(),)).sha256
def test_versions():
    s=replace(S,event_id=2,definition_version=2,start=20,end=30)
    r=compare_segments(m(S,s),(A,B),(a(),a(s,2)))
    assert r.segments[0].class_counts==((1,1,1),(1,2,0))
def test_point_boundary():
    s=replace(S,start=20,end=20)
    assert compare_segments(m(s),(A,B),(a(s,2),)).segments[1].statistics.total_events==1
    with pytest.raises(ValueError): compare_segments(m(s),(A,B),(a(s),))
def test_no_training():
    assert not compare_segments(m(),(A,),(a(),)).eligible_for_training
@pytest.mark.parametrize('segments,assignments',[((),()),((A,A),(a(),)),((A,replace(B,window=replace(B.window,start=19))),(a(),)),((A,),(a(),a())),((A,),(a(i=2),)),((B,),(a(i=2),)),((A,),(a(replace(S,annotation_revision=2)),)),((replace(A,window=replace(A.window,project_id=2)),),(a(),)),((replace(A,window=replace(A.window,video_sha256='b'*64)),),(a(),)),((replace(A,window=replace(A.window,video_id=2)),),(a(),)),((replace(A,window=replace(A.window,end=9)),),(a(),))])
def test_invalid(segments,assignments):
    with pytest.raises(ValueError): compare_segments(m(),segments,assignments)
