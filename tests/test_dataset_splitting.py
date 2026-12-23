from dataclasses import replace
import pytest
from src.datasets.manifest import SampleReference, DatasetManifest
from src.datasets.splitting import SplitMode, SplitPolicy, split_manifest


def sample(i, **kw):
    s = SampleReference(1,i,format(i,'064x'),i,1,(i,),(i,),1,1,0,1)
    return replace(s, **kw)


def manifest(*samples):
    return DatasetManifest(1,'test',1,tuple(samples))


def partition(result, s):
    return next(i for i,p in enumerate((result.train,result.validation,result.test)) if s.sample_id in p)

@pytest.mark.parametrize('mode',list(SplitMode))
def test_complete(mode):
    m=manifest(*(sample(i) for i in range(1,21)))
    r=split_manifest(m,SplitPolicy(mode))
    assert [len(r.train),len(r.validation),len(r.test)] == [14,3,3]
    assert set(r.train+r.validation+r.test)=={s.sample_id for s in m.samples}
    assert not r.eligible_for_training
    assert r.manifest_sha256==m.sha256
    assert r==split_manifest(m,SplitPolicy(mode))

@pytest.mark.parametrize('mode',list(SplitMode))
def test_subject_transitive(mode):
    a=sample(1); b=sample(2,subject_ids=(1,2)); c=sample(3,subject_ids=(2,))
    r=split_manifest(manifest(a,b,c,sample(4),sample(5)),SplitPolicy(mode))
    assert partition(r,a)==partition(r,b)==partition(r,c)


def test_video_alias():
    a=sample(1); b=sample(2,video_sha256=a.video_sha256,start=20,end=21)
    r=split_manifest(manifest(a,b,sample(3),sample(4)))
    assert partition(r,a)==partition(r,b)

@pytest.mark.parametrize('mode',[SplitMode.SUBJECT,SplitMode.INDEPENDENT_RANGE])
def test_overlap(mode):
    a=sample(1); b=sample(2,video_sha256=a.video_sha256,start=1,end=2)
    r=split_manifest(manifest(a,b,sample(3),sample(4)),SplitPolicy(mode))
    assert partition(r,a)==partition(r,b)


def test_gap():
    a=sample(1); b=sample(2,video_sha256=a.video_sha256,start=2,end=3)
    r=split_manifest(manifest(a,b,sample(3),sample(4)),SplitPolicy(SplitMode.INDEPENDENT_RANGE,gap=1))
    assert partition(r,a)==partition(r,b)


def test_independent_ranges():
    a=sample(1); b=sample(2,video_sha256=a.video_sha256,start=10,end=11)
    r=split_manifest(manifest(a,b,sample(3)),SplitPolicy(SplitMode.INDEPENDENT_RANGE,gap=1))
    assert partition(r,a)!=partition(r,b)


def test_insufficient():
    with pytest.raises(ValueError,match='three independent'):
        split_manifest(manifest(sample(1),sample(2)))

@pytest.mark.parametrize('kwargs',[{'ratios':(.8,.1,.2)},{'ratios':(1,0,0)},{'seed':True},{'gap':-1},{'gap':1},{'mode':'video'},{'ratios':(float('nan'),.5,.5)}])
def test_invalid(kwargs):
    with pytest.raises(ValueError): SplitPolicy(**kwargs)


def test_track():
    a=sample(1); b=sample(2,track_ids=(1,))
    r=split_manifest(manifest(a,b,sample(3),sample(4)))
    assert partition(r,a)==partition(r,b)


def test_hash_and_order():
    rows=[sample(i) for i in range(1,10)]
    a=split_manifest(manifest(*rows)); b=split_manifest(manifest(*reversed(rows)))
    assert a.sha256==b.sha256
    assert a.sha256!=split_manifest(manifest(*rows),SplitPolicy(seed=43)).sha256
