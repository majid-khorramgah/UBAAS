from dataclasses import replace, FrozenInstanceError
import hashlib
import pytest
from src.datasets.manifest import SampleReference, DatasetManifest


def sample(**kw):
    return replace(SampleReference(1, 2, 'a'*64, 3, 1, (4,), (5,), 6, 1, 0, 2), **kw)


def manifest(*samples):
    return DatasetManifest(1, 'urban-v1', 1, samples or (sample(),))


def test_roundtrip():
    m = manifest()
    assert DatasetManifest.from_json(m.to_json(), expected_sha256=m.sha256) == m
    assert not m.eligible_for_training


def test_order():
    a,b = sample(),sample(event_id=4)
    assert manifest(a,b).sha256 == manifest(b,a).sha256


def test_revision_changes_hash():
    assert manifest().sha256 != manifest(sample(annotation_revision=2)).sha256


def test_immutable():
    with pytest.raises(FrozenInstanceError):
        sample().end = 3


@pytest.mark.parametrize('kw',[{'project_id':True},{'video_sha256':'bad'},{'subject_ids':()},{'track_ids':(5,5)},{'start':float('nan')},{'end':-1},{'start':3},{'definition_version':0}])
def test_invalid_sample(kw):
    with pytest.raises(ValueError):
        sample(**kw)


@pytest.mark.parametrize('samples',[(sample(),sample()),(sample(),sample(annotation_revision=2)),(sample(project_id=2),),(sample(),sample(event_id=4,video_sha256='b'*64))])
def test_invalid_manifest(samples):
    with pytest.raises(ValueError):
        manifest(*samples)


def test_tamper():
    m=manifest()
    with pytest.raises(ValueError):
        DatasetManifest.from_json(m.to_json()+b' ',expected_sha256=m.sha256)


def test_noncanonical():
    p=manifest().to_json()+b' '
    with pytest.raises(ValueError):
        DatasetManifest.from_json(p,expected_sha256=hashlib.sha256(p).hexdigest())


def test_multilabel_and_group():
    a=sample(subject_ids=(4,7),track_ids=(5,8))
    b=replace(a,event_id=9,category_id=10)
    assert len(manifest(a,b).samples)==2


def test_point_event():
    assert sample(end=0).start == 0
