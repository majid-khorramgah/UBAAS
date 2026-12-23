"""Cross-stage acceptance using synthetic approved rows and local file hashes."""
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import pytest
from src.datasets.extraction import extract_rows
from src.datasets.manifest import DatasetManifest
from src.datasets.splitting import split_manifest
from src.datasets.leakage import audit_split
from src.datasets.distribution import analyze_distribution
from src.datasets.versioning import register_version, save_bundle


def rows(tmp_path):
    result = []
    for i in range(1, 7):
        path = tmp_path / f'{i}.bin'
        path.write_bytes(str(i).encode())
        state = dict(id=i, project_id=1, video_id=i, revision=1,
                     validation_status='approved', ethogram_snapshot={'definition_version':1},
                     start_time=0., end_time=2., participant_ids=[], is_multi_subject=False,
                     subject_id=i, track_id=i, behaviour_category_id=1)
        result.append(dict(state=state, approved_state=deepcopy(state), action='approve',
                           actor='researcher', reason='review', duration=10., file_path=str(path),
                           tracks=[dict(id=i, subject_id=i)]))
    return result


def extract(data, version=1):
    return extract_rows(data, project_id=1, dataset_id='acceptance', version=version)


def register(m, s, **kwargs):
    return register_version(m,s,code_sha256='a'*64,reviewer='researcher',reason='acceptance',confirmed=True,**kwargs)


def test_pipeline(tmp_path):
    m=extract(rows(tmp_path)).manifest
    restored=DatasetManifest.from_json(m.to_json(),expected_sha256=m.sha256)
    s=split_manifest(restored)
    assert audit_split(restored,s).passed
    d=analyze_distribution(restored,s)
    b=register(restored,s)
    assert b.record.distribution_sha256==d.sha256
    assert b.record.audit_sha256==audit_split(restored,s).sha256
    assert save_bundle(b,tmp_path/'version.json')==b.sha256
    assert not b.record.eligible_for_training


def test_revision_chain(tmp_path):
    data=rows(tmp_path); m=extract(data).manifest; b=register(m,split_manifest(m))
    data[0]['state']['revision']=2
    data[0]['approved_state']=deepcopy(data[0]['state'])
    m2=extract(data,2).manifest; b2=register(m2,split_manifest(m2),history=(b,))
    assert b2.record.changed==(1,) and b2.record.parent_sha256==b.sha256
    assert b.manifest.samples[0].annotation_revision==1


def test_stale_approval_excluded(tmp_path):
    data=rows(tmp_path); data[0]['state']['revision']=2
    r=extract(data); assert len(r.manifest.samples)==5 and r.exclusions[0].event_id==1
    assert audit_split(r.manifest,split_manifest(r.manifest)).passed


def test_invalid_partition_blocks_registration(tmp_path):
    m=extract(rows(tmp_path)).manifest; s=replace(split_manifest(m),test=())
    assert not audit_split(m,s).passed
    with pytest.raises(ValueError): analyze_distribution(m,s)
    with pytest.raises(ValueError): register(m,s)


def test_source_change_changes_manifest(tmp_path):
    data=rows(tmp_path); m=extract(data).manifest
    Path(data[0]['file_path']).write_bytes(b'changed')
    m2=extract(data).manifest
    assert m.sha256!=m2.sha256
    assert not audit_split(m2,split_manifest(m)).passed
