from dataclasses import replace
import pytest
from src.datasets.manifest import DatasetManifest, SampleReference
from src.analysis.behaviour_frequency import Observation
from src.analysis.temporal_distribution import analyze_temporal

H = 'a'*64
S = SampleReference(1,1,H,1,1,(1,),(1,),1,1,5,25)
O = Observation(1,1,H,0,30)


def run(samples=(S,), observations=(O,), edges=(0,10,20,30)):
    return analyze_temporal(DatasetManifest(1,'test',1,samples), edges=edges, observations=observations)


def test_duration_conservation():
    r = run()
    assert [b.classes[0].duration_seconds for b in r.bins] == [5,10,5]
    assert [b.classes[0].onsets for b in r.bins] == [1,0,0]
    assert [b.classes[0].active_events for b in r.bins] == [1,1,1]


def test_point_boundary():
    r = run((replace(S,start=10,end=10),))
    assert [b.classes[0].point_events for b in r.bins] == [0,1,0]
    assert sum(b.classes[0].duration_seconds for b in r.bins) == 0


def test_end_boundary():
    assert run((replace(S,end=10),)).bins[1].classes[0].active_events == 0


def test_final_point_rejected():
    with pytest.raises(ValueError): run((replace(S,start=30,end=30),))


def test_union_exposure():
    r = run(observations=(O,replace(O,start=5,end=15)))
    assert sum(b.observation_seconds for b in r.bins) == 30


def test_missing_exposure():
    r = run((replace(S,end=9),), (replace(O,end=10),))
    assert r.bins[1].classes[0].onsets_per_hour is None
    assert r.bins[0].classes[0].onsets_per_hour == 360


def test_gap_rejected():
    with pytest.raises(ValueError): run(observations=(replace(O,end=10),replace(O,start=20)))


def test_multivideo_exposure():
    r = run(observations=(O,replace(O,video_id=2,video_sha256='b'*64)))
    assert r.bins[0].observation_seconds == 20
    assert r.bins[0].classes[0].onsets_per_hour == 180


def test_group_count():
    r = run((replace(S,subject_ids=(1,2),track_ids=(1,2)),))
    assert r.bins[0].classes[0].unique_subjects == 2
    assert r.bins[0].classes[0].onsets == 1


def test_versions_and_concurrency():
    r = run((S,replace(S,event_id=2,definition_version=2,start=8,end=12)))
    assert len(r.bins[0].classes) == 2
    assert [b.concurrent_video_seconds for b in r.bins] == [2,2,0]


def test_peak_ties():
    r = run((S,replace(S,event_id=2,start=20,end=21)))
    assert [b.start for b in r.peak_onsets(1,1)] == [0,20]
    assert r.peak_onsets(2,1) == ()


def test_provenance():
    assert run().sha256 == run(observations=(O,O)).sha256
    assert run().sha256 != run(edges=(0,15,30)).sha256
    assert not run().eligible_for_training


@pytest.mark.parametrize('edges',[(0,0,30),(0,float('nan'),30),(0,True,30),(0,20),[0,30]])
def test_invalid_edges(edges):
    with pytest.raises(ValueError): run(edges=edges)


@pytest.mark.parametrize('observations',[(replace(O,project_id=2),),(replace(O,video_sha256='b'*64),),(O,replace(O,video_id=2)),(),(replace(O,start=6),)])
def test_invalid_observations(observations):
    with pytest.raises(ValueError): run(observations=observations)
