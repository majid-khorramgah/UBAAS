from dataclasses import replace
import pytest
from src.datasets.manifest import SampleReference, DatasetManifest
from src.datasets.splitting import DatasetSplit, SplitMode, SplitPolicy, split_manifest
from src.datasets.leakage import audit_split


def sample(i, **kw):
    return replace(SampleReference(1,i,format(i,'064x'),i,1,(i,),(i,),1,1,0,1), **kw)


def setup(*rows, mode=SplitMode.VIDEO, gap=0):
    m=DatasetManifest(1,'audit',1,rows)
    s=DatasetSplit(m.sha256,SplitPolicy(mode,gap=gap),*( (r.sample_id,) for r in rows))
    return m,s


def codes(m,s):
    return {f.code for f in audit_split(m,s).findings}

@pytest.mark.parametrize('mode',list(SplitMode))
def test_generated(mode):
    m=DatasetManifest(1,'audit',1,tuple(sample(i) for i in range(1,21)))
    r=audit_split(m,split_manifest(m,SplitPolicy(mode)))
    assert r.passed and not r.eligible_for_training and not r.findings
    assert r.sha256==audit_split(m,split_manifest(m,SplitPolicy(mode))).sha256

@pytest.mark.parametrize('field,code',[('subject_ids','shared_subject'),('track_ids','shared_track')])
def test_identity(field,code):
    m,s=setup(sample(1),sample(2,**{field:(1,2)}),sample(3))
    assert code in codes(m,s) and not audit_split(m,s).passed

@pytest.mark.parametrize('mode',list(SplitMode))
def test_video(mode):
    a=sample(1); m,s=setup(a,sample(2,video_sha256=a.video_sha256,start=10,end=11),sample(3),mode=mode)
    r=audit_split(m,s)
    assert r.findings[0].code=='shared_video'
    assert r.passed==(mode!=SplitMode.VIDEO)

@pytest.mark.parametrize('start,gap,conflict',[(.5,0,True),(1,0,True),(2,1,True),(2.01,1,False)])
def test_time(start,gap,conflict):
    a=sample(1); m,s=setup(a,sample(2,video_sha256=a.video_sha256,start=start,end=start+1),sample(3),mode=SplitMode.INDEPENDENT_RANGE,gap=gap)
    assert ('temporal_conflict' in codes(m,s))==conflict

@pytest.mark.parametrize('change,code',[('duplicate','duplicate_sample'),('cross','cross_partition_sample'),('missing','missing_sample'),('unknown','unknown_sample'),('hash','manifest_mismatch'),('empty','empty_partition')])
def test_structure(change,code):
    m,s=setup(sample(1),sample(2),sample(3))
    changes={'duplicate':dict(train=s.train*2),'cross':dict(train=s.train+s.test),'missing':dict(test=()),'unknown':dict(test=('f'*64,)),'hash':dict(manifest_sha256='f'*64),'empty':dict(test=())}
    s=replace(s,**changes[change]); assert code in codes(m,s); assert not audit_split(m,s).passed


def test_nested_interval():
    a=sample(1,end=100); b=sample(2,video_sha256=a.video_sha256,start=2,end=3); c=sample(3,video_sha256=a.video_sha256,start=90,end=91)
    m,s=setup(a,b,c,mode=SplitMode.SUBJECT)
    assert len([f for f in audit_split(m,s).findings if f.code=='temporal_conflict'])==2


def test_invalid_partition():
    m,s=setup(sample(1),sample(2),sample(3))
    with pytest.raises(ValueError): audit_split(m,replace(s,train=['bad']))
