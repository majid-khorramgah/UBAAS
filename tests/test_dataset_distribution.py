from dataclasses import replace
import json
import pytest
from src.datasets.manifest import DatasetManifest, SampleReference
from src.datasets.splitting import split_manifest
from src.datasets.distribution import analyze_distribution


def sample(i, **kw):
    return replace(SampleReference(1,i,format(i,'064x'),i,1,(i,),(i,),1,1,0,2), **kw)


def manifest(*rows):
    return DatasetManifest(1,'distribution',1,rows)


def test_counts():
    r=analyze_distribution(manifest(sample(1),sample(2),sample(3,category_id=2)))
    a,b=r.partitions[0].classes
    assert (a.events,b.events)==(2,1)
    assert a.fraction==2/3
    assert r.partitions[0].imbalance_ratio==2


def test_versions():
    r=analyze_distribution(manifest(sample(1),sample(2,definition_version=2)))
    assert [c.definition_version for c in r.partitions[0].classes]==[1,2]


def test_point_duration():
    r=analyze_distribution(manifest(sample(1),sample(2,start=1,end=1)))
    c=r.partitions[0].classes[0]
    assert (c.point_events,c.duration_seconds)==(1,2)


def test_unique_subjects_and_video_hash():
    r=analyze_distribution(manifest(sample(1,subject_ids=(1,2)),sample(2,subject_ids=(2,3),video_sha256=format(1,'064x'))))
    c=r.partitions[0].classes[0]
    assert (c.subjects,c.videos)==(3,1)


def test_missing_class():
    r=analyze_distribution(manifest(sample(1)),expected_classes=((2,1),))
    assert r.partitions[0].classes[1].events==0
    assert r.partitions[0].imbalance_ratio is None


def test_rare_threshold():
    m=manifest(sample(1))
    assert not analyze_distribution(m,minimum_events=1).partitions[0].classes[0].rare
    assert analyze_distribution(m,minimum_events=2).partitions[0].classes[0].rare


def test_split():
    m=manifest(*(sample(i,category_id=1+i%2) for i in range(1,21)))
    s=split_manifest(m)
    r=analyze_distribution(m,s)
    assert [p.events for p in r.partitions]==[20,14,3,3]
    assert r.split_sha256==s.sha256 and r.audit_sha256
    for i,c in enumerate(r.partitions[0].classes):
        assert c.events==sum(p.classes[i].events for p in r.partitions[1:])


def test_invalid_split():
    m=manifest(*(sample(i) for i in range(1,5)))
    s=split_manifest(m)
    with pytest.raises(ValueError,match='leakage'):
        analyze_distribution(m,replace(s,test=s.train))


def test_serialization():
    m=manifest(sample(1))
    r=analyze_distribution(m)
    assert r.sha256==analyze_distribution(m).sha256
    assert json.loads(r.to_json())['manifest_sha256']==m.sha256
    assert not r.eligible_for_training

@pytest.mark.parametrize('value',[0,-1,True,1.5])
def test_invalid_threshold(value):
    with pytest.raises(ValueError):
        analyze_distribution(manifest(sample(1)),minimum_events=value)

@pytest.mark.parametrize('value',[[(1,1)],((1,1),(1,1)),((0,1),),((1,),)])
def test_invalid_catalog(value):
    with pytest.raises(ValueError):
        analyze_distribution(manifest(sample(1)),expected_classes=value)
