from dataclasses import replace
import pytest
from src.datasets.manifest import DatasetManifest, SampleReference
from src.analysis.social_interaction import SocialClass, analyze_social

S = SocialClass(1,1,'SOCIAL')
G = SocialClass(2,1,'GROUP')
def event(i=1, subjects=(1,2), start=0, end=10, category=1, version=1, video=1):
    return SampleReference(1,video,str(video)*64,i,1,subjects,subjects,category,version,start,end)
def manifest(*events):
    return DatasetManifest(1,'social',1,events)
def test_group_projection():
    r=analyze_social(manifest(event(subjects=(1,2,3),category=2)),(G,)).classes[0]
    assert len(r.participants)==3 and not r.edges and r.density is None and not r.components

def test_social_projection():
    r=analyze_social(manifest(event(subjects=(1,2,3))),(S,)).classes[0]
    assert len(r.edges)==3 and r.density==1 and r.components==((1,2,3),)
    assert r.total_duration==10 and r.group_sizes==((3,1),)

def test_overlap():
    r=analyze_social(manifest(event(),event(2,start=5,end=15)),(S,)).classes[0]
    assert r.edges[0].total_duration==20 and r.edges[0].net_duration==15
    assert r.participants[0].net_duration==15 and r.edges[0].event_ids==(1,2)

def test_separate_videos():
    r=analyze_social(manifest(event(),event(2,video=2)),(S,)).classes[0]
    assert r.edges[0].net_duration==20

def test_components():
    r=analyze_social(manifest(event(),event(2,subjects=(3,4))),(S,)).classes[0]
    assert r.components==((1,2),(3,4)) and r.density==pytest.approx(1/3)

def test_point():
    r=analyze_social(manifest(event(end=0)),(S,)).classes[0]
    assert r.point_events==1 and r.mean_duration is None and r.edges[0].net_duration==0

def test_version():
    r=analyze_social(manifest(event(),event(2,version=2)),(S,))
    assert r.excluded_event_ids==(2,)

def test_empty_class():
    r=analyze_social(manifest(event()),(S,G)).classes[1]
    assert not r.event_ids and r.mean_duration is None and r.density is None

def test_hash():
    m=manifest(event(),event(2,category=2))
    assert analyze_social(m,(S,G)).sha256==analyze_social(m,(G,S)).sha256

@pytest.mark.parametrize('defs',[(),[S],(S,S),(None,)])
def test_bad_definitions(defs):
    with pytest.raises(ValueError): analyze_social(manifest(event()),defs)

@pytest.mark.parametrize('e,defs',[(event(subjects=(1,)),(S,)),(event(category=2,end=0),(G,)),(event(subjects=tuple(range(1,1500))),(S,))])
def test_bad_event(e,defs):
    with pytest.raises(ValueError): analyze_social(manifest(e),defs)

def test_duplicate_video():
    with pytest.raises(ValueError): analyze_social(manifest(event(),replace(event(2,video=2),video_sha256='1'*64)),(S,))

def test_invalid_kind():
    with pytest.raises(ValueError): SocialClass(1,1,'OTHER')
