from dataclasses import replace
import pytest
from src.datasets.manifest import SampleReference, DatasetManifest
from src.datasets import preparation as p
from src.behaviour.clip_extraction import (ClipSource, ClipRange, ClipPlan, TrackRevision, PlannedFrame, TrackFramePlan, BoxEvidence, ClipResult, PoseExtractorSpec)
from src.behaviour.contracts import RecognitionWindow, FrameSample, TrackSample, RGBCrop, Pose, Keypoint


def setup():
    s=SampleReference(1,2,'a'*64,3,1,(4,),(5,),6,1,0,1)
    m=DatasetManifest(1,'demo',1,(s,))
    source=ClipSource(1,2,'a'*64,2,10,10,2,True)
    span=ClipRange(0,1)
    plan=ClipPlan(source,span,(TrackRevision(5,1),),tuple(PlannedFrame(i,(TrackFramePlan(5,BoxEvidence(i+1,1,(0,0,5,5))),)) for i in span.indices))
    return s,m,plan


def test_range():
    s,m,plan=setup()
    assert p.sample_range(s,plan.source)==plan.span

@pytest.mark.parametrize('start,end',[(.1,.1),(0,3),(.1,.2)])
def test_bad_range(start,end):
    s,m,plan=setup()
    with pytest.raises(ValueError): p.sample_range(replace(s,start=start,end=end),plan.source)


def test_point():
    s,m,plan=setup()
    assert p.sample_range(replace(s,start=.5,end=.5),plan.source)==ClipRange(1,1)

@pytest.mark.parametrize('change',[{'project_id':2},{'video_id':3},{'video_sha256':'b'*64}])
def test_scope(change):
    s,m,plan=setup()
    with pytest.raises(ValueError): p.sample_range(s,replace(plan.source,**change))


def test_unknown():
    s,m,plan=setup()
    with pytest.raises(ValueError): p.prepare_sample(m,'unknown','unused',plan)


def test_pose_required():
    s,m,plan=setup()
    with pytest.raises(ValueError): p.prepare_sample(m,s.sample_id,'unused',plan,require_pose=True)

@pytest.mark.parametrize('has_pose',[True,False])
def test_preparation(monkeypatch,has_pose):
    s,m,plan=setup()
    pose=Pose('demo',(Keypoint(.5,.5,.9),)) if has_pose else None
    t=TrackSample(5,(0,0,.5,.5),RGBCrop(1,1,b'abc'),pose)
    w=RecognitionWindow(1,2,'a'*64,(5,),0,.5,(FrameSample(0,0,(t,)),FrameSample(1,.5,())))
    spec=PoseExtractorSpec('demo','1','demo',1) if has_pose else None
    monkeypatch.setattr(p,'extract_clip',lambda *args: ClipResult(plan,w,spec,(),3))
    result=p.prepare_sample(m,s.sample_id,'unused',plan)
    assert result.rgb_coverage==.5
    assert result.pose_coverage==(.5 if has_pose else 0)
    assert len(result.sha256)==64 and not result.eligible_for_training
    assert result.category_id==6
