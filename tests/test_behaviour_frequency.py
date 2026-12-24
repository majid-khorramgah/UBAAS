from dataclasses import replace
import pytest
from src.datasets.manifest import DatasetManifest, SampleReference
from src.analysis.behaviour_frequency import Observation, analyze_frequency

H='a'*64

def sample(i=1, **kw):
    return replace(SampleReference(1,1,H,i,1,(1,),(1,),1,1,0,10),**kw)

def manifest(*s):
    return DatasetManifest(1,'research',1,s)

def obs(**kw):
    return replace(Observation(1,1,H,0,20),**kw)

def test_statistics():
    r=analyze_frequency(manifest(sample(),sample(2,start=5,end=7),sample(3,start=8,end=8)))
    c=r.classes[0]
    assert (c.frequency,c.point_events,c.duration_events)==(3,1,2)
    assert (c.total_duration,c.mean_duration,c.median_duration,c.min_duration,c.max_duration,c.std_duration)==(12,6,6,2,10,4)
    assert c.net_video_duration==10
    assert c.events_per_observation_hour is None

def test_multisubject():
    r=analyze_frequency(manifest(sample(subject_ids=(1,2),track_ids=(1,2))))
    assert r.total_events==1 and r.net_subject_duration==20 and r.net_video_duration==10

def test_concurrent():
    r=analyze_frequency(manifest(sample(),sample(2,category_id=2,start=5,end=15),sample(3,start=2,end=8)))
    assert r.concurrent_video_duration==5 and r.net_video_duration==15 and r.total_duration==26

def test_versions():
    r=analyze_frequency(manifest(sample(),sample(2,definition_version=2)))
    assert len(r.classes)==2 and r.classes[0].relative_frequency==.5

def test_point_only():
    c=analyze_frequency(manifest(sample(end=0))).classes[0]
    assert c.mean_duration is None and c.std_duration is None and c.total_duration==0

def test_observation_union():
    r=analyze_frequency(manifest(sample()),observations=(obs(end=8),obs(start=5)))
    assert r.observation_seconds==20 and r.classes[0].events_per_observation_hour==180

def test_zero_event_video_exposure():
    r=analyze_frequency(manifest(sample()),observations=(obs(),obs(video_id=2,video_sha256='b'*64)))
    assert r.observation_seconds==40

def test_separate_video_time():
    r=analyze_frequency(manifest(sample(),sample(2,video_id=2,video_sha256='b'*64,category_id=2)))
    assert r.net_video_duration==20 and r.concurrent_video_duration==0

def test_hash_deterministic():
    m=manifest(sample())
    a,b=obs(),obs(start=5)
    r=analyze_frequency(m,observations=(a,b))
    assert r.sha256==analyze_frequency(m,observations=(b,a,a)).sha256
    assert not r.eligible_for_training
    assert r.sha256!=analyze_frequency(m).sha256

@pytest.mark.parametrize('observations',[(),(obs(start=1),),(obs(end=9),),(obs(project_id=2),),(obs(video_sha256='b'*64),),(obs(video_id=2),),(obs(end=4),obs(start=6))])
def test_invalid_coverage(observations):
    with pytest.raises(ValueError):
        analyze_frequency(manifest(sample()),observations=observations)

@pytest.mark.parametrize('kw',[{'start':True},{'end':float('nan')},{'start':20},{'video_id':0}])
def test_invalid_observation(kw):
    with pytest.raises(ValueError): obs(**kw)

def test_duplicate_video():
    with pytest.raises(ValueError): analyze_frequency(manifest(sample(),sample(2,video_id=2)))

def test_touching_classes():
    r=analyze_frequency(manifest(sample(),sample(2,category_id=2,start=10,end=20)))
    assert r.concurrent_video_duration==0
