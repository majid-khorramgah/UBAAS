"""Actual PostgreSQL replay through both tracker backends, including GMC."""
from dataclasses import replace
import json

import cv2
import numpy as np
import pytest
from sqlalchemy import select, func

from test_tracking_reference_service import saved
from src.database.connection import SessionLocal
from src.database.models import DetectionRun, TrackingRun, Video
from src.detection.provenance import file_sha256
from src.services.tracking_comparison_service import TrackingComparisonService
from src.tracking.evaluation_reference import TrackingReferenceDataset, TrackingReferenceError

GRIDS = {'bytetrack': {}, 'botsort': {}}


def dataset(ref, split='development'):
    return TrackingReferenceDataset('comparison-test', 'v1', split, (ref,))


def count(source):
    with SessionLocal() as session:
        return session.scalar(select(func.count()).select_from(TrackingRun).where(
            TrackingRun.detection_run_id == source))


def compare(saved, grids=GRIDS, **kwargs):
    _, source, ref = saved
    return TrackingComparisonService(SessionLocal).compare(
        dataset(ref), {ref.reference_id: source}, grids, **kwargs)


def test_real_both_trackers(saved):
    _, source, ref = saved
    before = count(source)
    report = compare(saved, {'bytetrack': {'track_buffer': [15, 30]}, 'botsort': {}})
    assert count(source) == before + 3
    assert report['schema_version'] == 2
    assert len(report['ranking']) == 3
    assert report['best_trial_index'] == report['ranking'][0]['trial_index']
    assert report['experiment']['sources'][ref.reference_id]['frame_count'] == 5
    assert len(report['experiment_sha256']) == 64
    assert report['result_scope'].startswith('tuning only')
    for trial in report['trials']:
        assert trial['reports'][0]['run']['detection_run_id'] == source
        assert trial['reports'][0]['run']['stored_frame_count'] == 5
        assert trial['summary']['continuity']['reference_tracks'] == 1
        assert trial['summary']['visibility']['unknown']['reference_samples'] == 3
        assert trial['summary']['visibility']['visible']['recall'] is None
    json.dumps(report, allow_nan=False)


@pytest.mark.parametrize('kind', ['hash', 'missing', 'dimensions', 'taxonomy', 'test', 'holdout',
                                   'missing_source', 'window', 'source_status'])
def test_reject_before_writes(saved, kind):
    _, source, ref = saved
    before = count(source)
    kwargs = {}
    sources = {ref.reference_id: source}
    split = 'development'
    if kind == 'hash':
        ref = replace(ref, source_sha256='b'*64)
    elif kind == 'missing':
        ref = replace(ref, frames=ref.frames+(replace(ref.frames[-1], frame_index=5),))
    elif kind == 'dimensions':
        ref = replace(ref, frames=tuple(replace(f, frame_width=640) for f in ref.frames))
    elif kind == 'taxonomy':
        ref = replace(ref, classes=(replace(ref.classes[0], class_name='walker'),))
    elif kind == 'test':
        split = 'test'
        ref = replace(ref, origin='reviewed')
    elif kind == 'holdout':
        kwargs['held_out'] = (dataset(replace(ref, origin='reviewed'), 'test'),)
    elif kind == 'missing_source':
        sources[ref.reference_id] = 2**50
    elif kind == 'window':
        kwargs['recovery_window'] = 0
    elif kind == 'source_status':
        with SessionLocal.begin() as s:
            s.get(DetectionRun, source).status = 'failed'
    with pytest.raises((ValueError, TrackingReferenceError)):
        TrackingComparisonService(SessionLocal).compare(dataset(ref, split), sources, GRIDS, **kwargs)
    assert count(source) == before


@pytest.fixture
def real_video(saved, tmp_path):
    run, source, ref = saved
    path = tmp_path / 'camera.avi'
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*'MJPG'), 25, (320, 240))
    assert writer.isOpened()
    try:
        pixels = np.random.default_rng(17).integers(0, 256, (240, 320, 3), dtype=np.uint8)
        for i in range(5):
            writer.write(np.roll(pixels, i*2, axis=1))
    finally:
        writer.release()
    digest = file_sha256(path)
    with SessionLocal.begin() as s:
        s.get(Video, ref.video_id).file_path = str(path)
        s.get(DetectionRun, source).source_sha256 = digest
    return (run, source, replace(ref, source_sha256=digest)), path


def test_real_gmc_and_fixed_camera(real_video):
    saved, _ = real_video
    before = count(saved[1])
    report = compare(saved, {'bytetrack': {}, 'botsort': {'gmc_method': ['none', 'sparseOptFlow']}})
    assert count(saved[1]) == before + 3
    assert report['trials'][1]['configuration']['gmc_method'] == 'sparseOptFlow'
    assert report['trials'][1]['reports'][0]['run']['stored_frame_count'] == 5


def test_gmc_reject_changed_file(real_video):
    saved, path = real_video
    before = count(saved[1])
    with path.open('ab') as out:
        out.write(b'changed')
    with pytest.raises(ValueError, match='SHA-256'):
        compare(saved, {'bytetrack': {}, 'botsort': {'gmc_method': ['sparseOptFlow']}})
    assert count(saved[1]) == before


def test_gmc_reject_missing_file(saved):
    before = count(saved[1])
    with pytest.raises(FileNotFoundError):
        compare(saved, {'bytetrack': {}, 'botsort': {'gmc_method': ['sparseOptFlow']}})
    assert count(saved[1]) == before


def test_existing_output_never_starts_runs(saved, tmp_path):
    from scripts.compare_trackers import main
    _, source, ref = saved
    before = count(source)
    ds, plan, out = (tmp_path / name for name in ('ds.json', 'plan.json', 'out.json'))
    ds.write_text(json.dumps(dataset(ref).to_dict()), encoding='utf-8')
    plan.write_text(json.dumps({'sources': {ref.reference_id: source}, 'grids': GRIDS}), encoding='utf-8')
    out.write_text('previous', encoding='utf-8')
    assert main(['--dataset', str(ds), '--plan', str(plan), '--output', str(out)]) == 1
    assert out.read_text(encoding='utf-8') == 'previous'
    assert count(source) == before
