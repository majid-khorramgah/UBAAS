import copy
import pytest
from src.datasets.extraction import extract_rows, hash_video


def row():
    s=dict(id=1,project_id=1,video_id=2,revision=2,validation_status='approved',ethogram_snapshot={'definition_version':1},start_time=1.,end_time=2.,participant_ids=[],is_multi_subject=False,subject_id=3,track_id=4,behaviour_category_id=5)
    return dict(state=s,approved_state=copy.deepcopy(s),action='approve',actor='a',reason='r',duration=10.,file_path='video.mp4',tracks=[dict(id=4,subject_id=3)])


def run(*rows, **kw):
    return extract_rows(rows,project_id=1,dataset_id='test',version=1,video_hasher=kw.get('hasher',lambda p:'a'*64))


def test_approved():
    r=run(row()); assert r.manifest.samples[0].track_ids==(4,); assert not r.manifest.eligible_for_training

@pytest.mark.parametrize('status',['pending','rejected'])
def test_status(status):
    r=row(); r['state']['validation_status']=status; assert run(r).exclusions[0].reason=='not_approved'

@pytest.mark.parametrize('field,value',[('action','correct'),('actor',''),('reason',''),('approved_state',None)])
def test_approval(field,value):
    r=row(); r[field]=value; assert run(r).exclusions[0].reason=='missing_current_approval'


def test_stale():
    r=row(); r['state']['revision']=3; assert run(r).manifest is None


def test_definition():
    r=row(); r['state']['ethogram_snapshot']=None; r['approved_state']=copy.deepcopy(r['state']); assert run(r).exclusions[0].reason=='missing_definition'

@pytest.mark.parametrize('tracks',[[],[dict(id=9,subject_id=3)],[dict(id=4,subject_id=7)],[dict(id=4,subject_id=3),dict(id=5,subject_id=3)]])
def test_tracks(tracks):
    r=row(); r['tracks']=tracks; assert run(r).exclusions[0].reason=='missing_or_ambiguous_tracks'


def test_group():
    r=row(); r['state'].update(is_multi_subject=True,participant_ids=[3,6],subject_id=None,track_id=None); r['approved_state']=copy.deepcopy(r['state']); r['tracks'].append(dict(id=7,subject_id=6)); assert run(r).manifest.samples[0].track_ids==(4,7)


def test_scope():
    r=row(); r['state']['project_id']=2
    with pytest.raises(ValueError): run(r)


def test_duplicate():
    with pytest.raises(ValueError): run(row(),row())


def test_duration():
    r=row(); r['duration']=1.; assert run(r).manifest is None


def test_missing_video():
    def fail(p): raise OSError()
    assert run(row(),hasher=fail).exclusions[0].reason=='video_unavailable'


def test_hash(tmp_path):
    p=tmp_path/'v'; p.write_bytes(b'abc'); assert hash_video(p)=='ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad'


def test_empty(): assert run().manifest is None
