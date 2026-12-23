import json
from hashlib import sha256
import pytest
from src.behaviour.prediction_provenance import PredictionRecord, canonical, save, load, SCHEMA


def record(**changes):
    data = dict(schema=SCHEMA, kind='recognition', eligible_for_training=False,
                code_sha256='a'*64, settings={}, environment={}, prediction={})
    data.update(changes)
    p = canonical(data)
    return PredictionRecord(p, sha256(p).hexdigest())


def test_roundtrip(tmp_path):
    r = record(); p = tmp_path/'record.json'
    save(r,p)
    assert load(p,expected_sha256=r.sha256)==r
    assert not r.eligible_for_training


def test_no_overwrite(tmp_path):
    r=record(); p=tmp_path/'r'; save(r,p)
    with pytest.raises(FileExistsError): save(r,p)


def test_tamper(tmp_path):
    r=record(); p=tmp_path/'r'; save(r,p)
    p.write_bytes(p.read_bytes()+b' ')
    with pytest.raises(ValueError): load(p,expected_sha256=r.sha256)


def test_wrong_hash(tmp_path):
    r=record(); p=tmp_path/'r'; save(r,p)
    with pytest.raises(ValueError): load(p,expected_sha256='b'*64)


@pytest.mark.parametrize('changes',[{'schema':'v2'},{'eligible_for_training':True},{'kind':'unknown'},{'code_sha256':'bad'},{'settings':[]},{'prediction':None}])
def test_invalid(changes):
    with pytest.raises(ValueError): record(**changes)


def test_copy():
    r=record(settings={'threshold':.5}); r.data()['settings']['threshold']=0
    assert r.data()['settings']['threshold']==.5


def test_canonical():
    assert canonical({'b':1,'a':2})==canonical({'a':2,'b':1})
    with pytest.raises(ValueError): canonical({'a':float('nan')})
