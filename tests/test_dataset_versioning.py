from dataclasses import replace
import pytest
from src.datasets.manifest import DatasetManifest, SampleReference
from src.datasets.splitting import split_manifest
from src.datasets.versioning import register_version, save_bundle


def manifest(version=1):
    return DatasetManifest(1,'demo',version,tuple(SampleReference(1,i,format(i,'064x'),i,1,(i,),(i,),1,1,0,2) for i in range(1,5)))


def register(m, **kw):
    args=dict(code_sha256='a'*64,reviewer='researcher',reason='review',confirmed=True)
    args.update(kw)
    return register_version(m,split_manifest(m),**args)


def test_first():
    b=register(manifest()); assert b.record.added==(1,2,3,4); assert b.record.parent_sha256 is None; assert not b.record.eligible_for_training


def test_chain():
    a=register(manifest()); b=register(manifest(2),history=(a,)); assert b.record.parent_sha256==a.sha256; assert not b.record.changed


def test_changes():
    a=register(manifest()); m=manifest(2); rows=(replace(m.samples[0],annotation_revision=2),*m.samples[2:],replace(m.samples[1],event_id=5)); b=register(replace(m,samples=rows),history=(a,)); assert (b.record.added,b.record.removed,b.record.changed)==((5,),(2,),(1,))

@pytest.mark.parametrize('kw',[dict(confirmed=False),dict(code_sha256='bad'),dict(reviewer=' '),dict(reason=''),dict(history=[] )])
def test_invalid(kw):
    with pytest.raises(ValueError): register(manifest(),**kw)


def test_missing_history():
    with pytest.raises(ValueError): register(manifest(2))


def test_tampered_history():
    a=replace(register(manifest()),audit_json=b'bad')
    with pytest.raises(ValueError): register(manifest(2),history=(a,))


def test_wrong_scope():
    a=register(manifest()); m=replace(manifest(2),dataset_id='other')
    with pytest.raises(ValueError): register(m,history=(a,))


def test_bad_split():
    m=manifest(); s=replace(split_manifest(m),test=())
    with pytest.raises(ValueError): register_version(m,s,code_sha256='a'*64,reviewer='a',reason='r',confirmed=True)


def test_save(tmp_path):
    b=register(manifest()); p=tmp_path/'bundle.json'; assert save_bundle(b,p)==b.sha256; assert p.read_bytes()==b.to_json()
    with pytest.raises(FileExistsError): save_bundle(b,p)


def test_revision_regression():
    m=manifest(); a=register(replace(m,samples=(replace(m.samples[0],annotation_revision=2),*m.samples[1:])))
    with pytest.raises(ValueError): register(manifest(2),history=(a,))
