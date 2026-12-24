from dataclasses import replace
import pytest
from src.datasets.manifest import DatasetManifest, SampleReference
from src.analysis.behaviour_frequency import Observation
from src.analysis.subject_summary import SubjectObservation, analyze_subjects

H='a'*64

def sample(i=1, **kw):
    return replace(SampleReference(1,1,H,i,1,(1,),(1,),1,1,0,10), **kw)

def manifest(*s):
    return DatasetManifest(1,'research',1,s)

def obs(sid=1, **kw):
    return SubjectObservation(sid,replace(Observation(1,1,H,0,20),**kw))

def test_group():
    r=analyze_subjects(manifest(sample(subject_ids=(1,2),track_ids=(1,2))))
    assert r.total_events==1 and r.total_participations==2 and r.net_person_seconds==20
    assert r.subjects[0].partner_ids==(2,) and r.subjects[0].multi_subject_events==1
    assert r.subjects[0].individual_track_ids==()
    assert r.subjects[0].classes[0].net_subject_duration==10

def test_overlap():
    r=analyze_subjects(manifest(sample(),sample(2,category_id=2,start=5,end=15))).subjects[0]
    assert (r.total_duration,r.net_duration,r.concurrent_duration)==(20,15,5)

def test_different_people():
    r=analyze_subjects(manifest(sample(),sample(2,subject_ids=(2,),track_ids=(2,),category_id=2)))
    assert all(s.concurrent_duration==0 for s in r.subjects)

def test_versions():
    assert len(analyze_subjects(manifest(sample(),sample(2,definition_version=2))).subjects[0].classes)==2

def test_point():
    r=analyze_subjects(manifest(sample(end=0))).subjects[0]
    assert r.frequency==1 and r.net_duration==0 and r.classes[0].mean_duration is None

def test_tracks():
    r=analyze_subjects(manifest(sample(),sample(2,track_ids=(3,)))).subjects[0]
    assert r.individual_track_ids==(1,3)

def test_videos():
    r=analyze_subjects(manifest(sample(),sample(2,video_id=2,video_sha256='b'*64))).subjects[0]
    assert r.video_ids==(1,2) and r.net_duration==20

def test_rates():
    r=analyze_subjects(manifest(sample()),observations=(obs(),obs(start=5))).subjects[0]
    assert r.observation_seconds==20 and r.events_per_observation_hour==180

def test_unknown_rate():
    assert analyze_subjects(manifest(sample())).subjects[0].events_per_observation_hour is None

@pytest.mark.parametrize('windows',[(),(obs(2),),(obs(start=1),),(obs(project_id=2),),(obs(video_sha256='b'*64),)])
def test_invalid(windows):
    with pytest.raises(ValueError): analyze_subjects(manifest(sample()),observations=windows)

def test_incomplete():
    with pytest.raises(ValueError): analyze_subjects(manifest(sample(subject_ids=(1,2))),observations=(obs(),))

def test_individual_coverage():
    with pytest.raises(ValueError): analyze_subjects(manifest(sample(subject_ids=(1,2))),observations=(obs(),obs(2,start=5)))

def test_hash():
    m=manifest(sample())
    a,b=obs(),obs(start=5)
    r=analyze_subjects(m,observations=(a,b))
    assert r.sha256==analyze_subjects(m,observations=(b,a,a)).sha256
    assert not r.eligible_for_training

def test_duplicate_source():
    with pytest.raises(ValueError): analyze_subjects(manifest(sample(),sample(2,video_id=2)))
