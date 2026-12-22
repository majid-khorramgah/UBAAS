"""Phase 9 acceptance: native export, appearance evidence and independent review.

The frames and checkpoint are synthetic contract fixtures. Similarity scores
are not used as continuity ground truth or evidence of real-world accuracy.
"""
from dataclasses import replace
from hashlib import sha256
import json

import numpy as np
import pytest
from sqlalchemy import select

from src.database.connection import SessionLocal
from src.database.models import Subject, Track, TrackingObservationRecord
from src.detection import FrameInput
from src.reid import (
    AppearanceGallery, OSNetConfig, OSNetExtractor, TrackKey,
    collect_track_spans, compare_tracks, extract_frame_appearance,
    generate_continuity_candidates, export_evaluation_report,
    verify_evaluation_export, ReviewStatus,
)
from src.reid.osnet_export import OSNetExportConfig, export_osnet
from src.services import ReIDEvaluationService, ReIDPersistenceService
from src.tracking import TrackingInput
from test_reid_persistence import source, svc, raw, create, candidate, policy, review
from test_reid_osnet_export import checkpoint


@pytest.fixture(scope='module')
def native_export(checkpoint, tmp_path_factory):
    folder = tmp_path_factory.mktemp('phase9-native-export')
    cfg = OSNetExportConfig(checkpoint, sha256(checkpoint.read_bytes()).hexdigest(),
                           folder/'synthetic.pt2', 'synthetic-contract-only')
    report = export_osnet(cfg)
    assert report['loaded_feature_tensors'] == 565
    assert report['adapter_embedding_norm'] == pytest.approx(1)
    return OSNetConfig(cfg.output, report['export_sha256'], cfg.version)


def appearance_inputs(source):
    # Same observation sequence as the real PostgreSQL fixture, with
    # generated pixels rather than real pedestrian footage.
    for i, result in enumerate(source['results']):
        y, x = np.indices((240, 320))
        image = np.stack(((x+i*17)%256, (y+i*29)%256, (x+y+i*11)%256), axis=-1).astype(np.uint8)
        yield TrackingInput(raw(i), FrameInput(i, i/25, image)), result


def collect_gallery(source, config):
    with OSNetExtractor(config) as extractor:
        gallery = AppearanceGallery(extractor.model, capacity=2)
        outputs = []
        for frame, result in appearance_inputs(source):
            original = frame.frame.image.copy()
            out = extract_frame_appearance(source['video_id'], frame, result, extractor)
            assert np.array_equal(frame.frame.image, original)
            assert gallery.add_frame(out) == len(out.embeddings)
            outputs.append(out)
            for embedding in out.embeddings:
                assert embedding.model == extractor.model
                assert len(embedding.vector) == 512
                assert np.linalg.norm(embedding.vector) == pytest.approx(1)
    assert extractor.is_closed
    return gallery, outputs


def identity_state(source):
    with SessionLocal.begin() as session:
        return (
            tuple(session.execute(select(Subject.id, Subject.subject_code, Subject.notes)
                                  .where(Subject.project_id==source['project_id'])
                                  .order_by(Subject.id))),
            tuple(session.execute(select(Track.id, Track.subject_id, Track.track_code,
                                         Track.start_time, Track.end_time)
                                  .where(Track.video_id==source['video_id']).order_by(Track.id))),
            tuple(session.execute(select(TrackingObservationRecord.id,
                                         TrackingObservationRecord.state,
                                         TrackingObservationRecord.x1,
                                         TrackingObservationRecord.x2,
                                         TrackingObservationRecord.y1,
                                         TrackingObservationRecord.y2)
                                  .where(TrackingObservationRecord.run_id==source['run_id'])
                                  .order_by(TrackingObservationRecord.id))),
        )


def independent_reference(source, tmp_path):
    video, session = source['video_id'], source['results'][0].tracking_session_id
    path = tmp_path/'reference.json'
    path.write_text(json.dumps(dict(schema_version=1, reference_id='synthetic-phase9-reference',
        video_id=video, tracking_session_id=session, annotation_source='Independent fixture labels',
        version='v1', pairs=[
            dict(previous_tracker_id=1, following_tracker_id=2, label='positive'),
            dict(previous_tracker_id=1, following_tracker_id=3, label='positive'),
            dict(previous_tracker_id=2, following_tracker_id=3, label='negative'),
            dict(previous_tracker_id=3, following_tracker_id=1, label='uncertain'),
        ])), encoding='utf-8')
    return path


def test_native_export_to_appearance_matching(native_export, source):
    before = identity_state(source)
    gallery, outputs = collect_gallery(source, native_export)
    video, session = source['video_id'], source['results'][0].tracking_session_id
    a, b, c = (TrackKey(video, session, tid) for tid in (1, 2, 3))
    assert gallery.keys() == (a, b, c)
    assert [len(gallery.samples(k)) for k in (a, b, c)] == [1, 1, 2]
    assert [len(out.embeddings) for out in outputs] == [1, 1, 1, 1, 0]
    assert len(outputs[-1].skipped) == 1
    assert outputs[-1].skipped[0].reason == 'no_detection'
    held = tuple(gallery.samples(k) for k in gallery.keys())
    for left, right in ((a, b), (a, c), (b, c)):
        for strategy in ('mean', 'max', 'top_k'):
            score = compare_tracks(gallery, left, right, strategy=strategy, top_k=1)
            assert np.isfinite(score.score) and -1 <= score.score <= 1
            assert score.pair_count == len(gallery.samples(left))*len(gallery.samples(right))
            assert compare_tracks(gallery, right, left, strategy=strategy, top_k=1).score == pytest.approx(score.score)
    assert tuple(gallery.samples(k) for k in gallery.keys()) == held
    with pytest.raises(ValueError, match='same video and session'):
        compare_tracks(gallery, a, replace(b, tracking_session_id='different-session'))
    assert identity_state(source) == before


def test_native_appearance_and_persisted_review_workflow(native_export, source, svc, tmp_path):
    # Seed a pre-existing researcher-owned assignment, so the test detects
    # either an unwanted reassignment or the deletion of that relationship.
    with SessionLocal.begin() as session:
        subject = Subject(project_id=source['project_id'], subject_code='existing-subject')
        session.add(subject)
        session.flush()
        session.add(Track(video_id=source['video_id'], subject_id=subject.id,
                          track_code='existing-manual-track', start_time=0.0,
                          end_time=0.04, is_manual=True))
    initial = identity_state(source)
    original = generate_continuity_candidates(
        collect_track_spans(source['video_id'], source['results']), policy())
    gallery, _ = collect_gallery(source, native_export)
    keys = gallery.keys()
    assert compare_tracks(gallery, keys[0], keys[1]).pair_count == 1
    # Appearance is independently reviewable evidence: existing continuity
    # proposals remain geometry/time based and do not silently use scores.
    bid = create(svc, source)
    assert svc.load(bid).batch == original
    path = independent_reference(source, tmp_path)
    kwargs = dict(experiment_id='phase9-acceptance', split='development',
                  comparison_policies=(policy(max_gap_seconds=.05), policy()), top_ks=(1, 2, 5))
    expected = ReIDEvaluationService(SessionLocal).evaluate_file(bid, path, **kwargs)
    # Intentionally contradict the independently declared reference.
    snapshot = svc.load(bid)
    review(svc, bid, candidate(snapshot, 2, 3), action='approve')
    review(svc, bid, candidate(snapshot, 1, 2), action='reject')
    fresh = ReIDPersistenceService(SessionLocal).load(bid)
    assert fresh.summary.approved == fresh.summary.rejected == 1
    assert fresh.summary.pending == 1
    assert {case.status for case in fresh.cases} == {ReviewStatus.APPROVED, ReviewStatus.REJECTED, ReviewStatus.PENDING}
    actual = ReIDEvaluationService(SessionLocal).evaluate_file(bid, path, **kwargs)
    assert expected == actual
    assert actual.reference_sha256 == sha256(path.read_bytes()).hexdigest()
    assert actual.errors.counts.true_positive == 2 and actual.errors.counts.false_positive == 1
    assert actual.persisted_source.batch_id == bid
    assert actual.persisted_source.tracking_run_id == source['run_id']
    assert actual.policy_comparison.trials[1].pooled_counts == actual.errors.counts

    # Both export modes verify; the JSON evidence excludes embeddings and
    # researcher identifiers. Re-export for byte-for-byte reproducibility.
    for name, include in [('summary', False), ('diagnostics', True)]:
        out = tmp_path/name
        manifest = export_evaluation_report(actual, out, include_diagnostics=include)
        assert verify_evaluation_export(out) == manifest
        payload = json.loads((out/'report.json').read_text(encoding='utf-8'))
        assert ('diagnostics' in payload['report']['errors']) == include
        raw_json = (out/'report.json').read_text(encoding='utf-8')
        assert '"vector"' not in raw_json and 'researcher-test' not in raw_json
        other = tmp_path/(name+'-repeat')
        assert export_evaluation_report(actual, other, include_diagnostics=include) == manifest
        assert all((out/f.name).read_bytes() == (other/f.name).read_bytes() for f in manifest.files)
        with pytest.raises(FileExistsError):
            export_evaluation_report(actual, out)
    assert identity_state(source) == initial


def test_capped_queue_and_held_out_reference_acceptance(source, svc, tmp_path):
    bid = create(svc, source, policy=policy(max_candidates=1))
    path = independent_reference(source, tmp_path)
    evaluator = ReIDEvaluationService(SessionLocal)
    kwargs = dict(experiment_id='phase9-held-out', split='test', top_ks=(1, 5))
    before = identity_state(source)
    result = evaluator.evaluate_file(bid, path, **kwargs)
    assert result.errors.retained_count == 1
    assert result.errors.eligible_count == 3
    assert result.errors.omitted_candidate_count == 2
    assert result.policy_comparison is None
    assert result.errors.scope == result.persisted_source.scope
    with pytest.raises(ValueError, match='test split'):
        evaluator.evaluate_file(bid, path, **kwargs, comparison_policies=(policy(),))
    manifest = export_evaluation_report(result, tmp_path/'held-out')
    assert verify_evaluation_export(tmp_path/'held-out') == manifest
    assert svc.list_batches(source['run_id']) == (bid,)
    assert identity_state(source) == before
