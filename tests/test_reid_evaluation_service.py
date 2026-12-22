"""Integration tests for database-backed local continuity research reports."""
from dataclasses import asdict, replace
import csv
from hashlib import sha256
import json

import pytest
from sqlalchemy import select, update
from sqlalchemy import event

from src.database.connection import SessionLocal, engine
from src.database.models import (
    DetectionRun, ReIDReviewCandidate, ReIDReviewEvent, TrackingFrame,
    TrackingObservationRecord, TrackingRun,
)
from src.reid import (
    ContinuityPair, EvaluationReference, ReferenceDataset, ReferenceLabel,
    ReferencePair, TrackKey, MissReason, PersistedEvaluationProvenance,
    build_research_evaluation_report, collect_track_spans, export_evaluation_report,
    verify_evaluation_export,
)
from src.services import ReIDEvaluationService, ReIDPersistenceError
from test_reid_persistence import source, svc, create, candidate, review, policy

P, N, U = ReferenceLabel.POSITIVE, ReferenceLabel.NEGATIVE, ReferenceLabel.UNCERTAIN
LABELS = ((1, 2, P), (1, 3, P), (2, 3, N), (3, 1, U))


def dataset(source, labels=LABELS, *, scope=None):
    video, session = scope or (source['video_id'], source['results'][0].tracking_session_id)
    ref = EvaluationReference('synthetic-ref', video, session, tuple(
        ReferencePair(ContinuityPair(TrackKey(video, session, a), TrackKey(video, session, b)), label)
        for a, b, label in labels))
    return ReferenceDataset(ref, 'Independent synthetic labels', 'v1', sha256(b'synthetic').hexdigest())


@pytest.fixture
def evaluator():
    return ReIDEvaluationService(SessionLocal)


def evaluate(evaluator, bid, source, *, labels=LABELS, **kwargs):
    return evaluator.evaluate(bid, dataset(source, labels), **(
        dict(experiment_id='experiment-998', split='development', top_ks=(1, 2, 5)) | kwargs))


def test_persisted_evaluation_matches_original_and_provenance(evaluator, svc, source):
    bid = create(svc, source)
    snapshot = svc.load(bid)
    result = evaluate(evaluator, bid, source)
    provenance = result.persisted_source
    assert provenance == PersistedEvaluationProvenance(
        bid, source['run_id'], source['detection_run_id'], source['project_id'],
        source['video_id'], source['results'][0].tracking_session_id,
        0, 4, 1, snapshot.fingerprint)
    expected = build_research_evaluation_report(
        'experiment-998', snapshot.batch, dataset(source),
        spans=collect_track_spans(source['video_id'], source['results']),
        scope=provenance.scope, split='development', top_ks=(1, 2, 5))
    assert replace(result, persisted_source=None) == expected
    assert (result.errors.counts.true_positive, result.errors.counts.false_positive) == (2, 1)


def test_complete_source_not_only_retained_candidates(evaluator, svc, source):
    bid = create(svc, source, policy=policy(max_candidates=1))
    loaded = svc.load_evaluation_source(bid)
    assert {s.key.tracker_id for s in loaded.spans} == {1, 2, 3}
    assert len(loaded.batch.candidates) == 1
    result = evaluate(evaluator, bid, source, labels=((1, 2, P), (1, 3, P), (2, 3, P)))
    assert result.errors.counts.false_negative == 2
    assert {x.reason: x.count for x in result.errors.missed_positives_by_reason if x.count} == {MissReason.OUTPUT_CAP: 2}


def test_slice_uses_only_requested_frames(evaluator, svc, source):
    bid = create(svc, source, first_frame=0, last_frame=1)
    result = evaluate(evaluator, bid, source, labels=((1, 2, P), (1, 3, P)))
    assert result.persisted_source.last_frame == 1
    assert result.errors.unique_track_count == 2
    assert result.errors.counts.true_positive == 1
    assert {x.reason: x.count for x in result.errors.missed_positives_by_reason if x.count} == {MissReason.MISSING_FOLLOWING_SPAN: 1}


def test_empty_slice_keeps_independent_scope(evaluator, svc, source):
    bid = create(svc, source, first_frame=4, last_frame=4)
    result = evaluate(evaluator, bid, source, labels=((1, 2, P),))
    assert result.errors.retained_count == result.errors.unique_track_count == 0
    assert result.errors.counts.false_negative == 1
    assert {x.reason: x.count for x in result.errors.missed_positives_by_reason if x.count} == {MissReason.MISSING_BOTH_SPANS: 1}


def test_no_reference_pairs_does_not_infer_negatives(evaluator, svc, source):
    result = evaluate(evaluator, create(svc, source), source, labels=())
    assert result.errors.counts.unlabelled_predictions == 3
    assert result.errors.counts.false_positive == result.errors.counts.true_negative == 0


def test_reviews_do_not_change_report_or_mutate_database(evaluator, svc, source):
    bid = create(svc, source)
    before = evaluate(evaluator, bid, source)
    review(svc, bid, candidate(svc.load(bid), 2, 3))  # approve a reference negative
    review(svc, bid, candidate(svc.load(bid), 1, 2), action='reject') # reject a positive
    snapshot = svc.load(bid)
    emitted = []
    def capture(conn, cursor, statement, parameters, context, executemany):
        emitted.append(statement.strip().split()[0].upper())
    event.listen(engine, 'before_cursor_execute', capture)
    try:
        after = evaluate(evaluator, bid, source)
    finally:
        event.remove(engine, 'before_cursor_execute', capture)
    assert before == after
    assert emitted and set(emitted) == {'SELECT'}
    assert svc.load(bid) == snapshot


@pytest.mark.parametrize('split', ['development', 'validation'])
def test_policy_comparison_reuses_same_source(evaluator, svc, source, split):
    bid = create(svc, source)
    result = evaluate(evaluator, bid, source, split=split,
                      comparison_policies=(policy(max_gap_seconds=.05), policy()))
    comparison = result.policy_comparison
    assert comparison.split == split
    assert comparison.cases[0].spans_sha256 == result.errors.spans_sha256
    assert comparison.cases[0].scope == result.persisted_source.scope
    assert comparison.trials[1].pooled_counts == result.errors.counts
    assert svc.list_batches(source['run_id']) == (bid,)


def test_test_split_only_fixed_policy(evaluator, svc, source):
    bid = create(svc, source)
    assert evaluate(evaluator, bid, source, split='test').policy_comparison is None
    with pytest.raises(ValueError, match='test split'):
        evaluate(evaluator, bid, source, split='test', comparison_policies=(policy(),))


def test_comparison_work_budget(evaluator, svc, source):
    with pytest.raises(ValueError, match='budget'):
        evaluate(evaluator, create(svc, source), source,
                 comparison_policies=(policy(),), max_total_pair_checks=1)


@pytest.mark.parametrize('scope_kind', ['video','session','empty_batch'])
def test_reference_scope_must_match(evaluator, svc, source, scope_kind):
    empty = scope_kind == 'empty_batch'
    bid = create(svc, source, **(dict(first_frame=4,last_frame=4) if empty else {}))
    video, session = source['video_id'], source['results'][0].tracking_session_id
    scope = (video + 1, session) if scope_kind == 'video' else (video, 'different-session')
    with pytest.raises(ValueError, match='scope'):
        evaluator.evaluate(bid, dataset(source, (), scope=scope),
                           experiment_id='scope', split='test')


@pytest.mark.parametrize('bad', [0,-1,True,None,'1',2**63-1])
def test_invalid_or_missing_batch_id(evaluator, source, bad):
    with pytest.raises(ReIDPersistenceError):
        evaluate(evaluator, bad, source)


def test_frame_budget_checked_again(evaluator, svc, source):
    bid = create(svc, source)
    with pytest.raises(ReIDPersistenceError, match='frame budget'):
        evaluate(ReIDEvaluationService(SessionLocal, max_frames=4), bid, source)


@pytest.mark.parametrize('target', ['tracking','detection'])
def test_run_status_checked_again(evaluator, svc, source, target):
    bid = create(svc, source)
    with SessionLocal.begin() as s:
        if target == 'tracking':
            s.execute(update(TrackingRun).where(TrackingRun.id==source['run_id'])
                      .values(status='running', finished_at=None))
        else:
            s.execute(update(DetectionRun).where(DetectionRun.id==source['detection_run_id'])
                      .values(status='failed'))
    with pytest.raises(ReIDPersistenceError, match='completed|Completed'):
        evaluate(evaluator, bid, source)


def test_missing_source_frame_rejected(evaluator, svc, source):
    bid = create(svc, source)
    with SessionLocal.begin() as s:
        frame = s.scalars(select(TrackingFrame).where(TrackingFrame.run_id==source['run_id'])
                          .order_by(TrackingFrame.id)).all()[1]
        s.delete(frame)
    with pytest.raises(ReIDPersistenceError, match='Missing'):
        evaluate(evaluator, bid, source)


def test_changed_source_endpoints_rejected_by_replay(evaluator, svc, source):
    bid = create(svc, source)
    with SessionLocal.begin() as s:
        s.execute(update(TrackingObservationRecord).where(
            TrackingObservationRecord.run_id==source['run_id'],
            TrackingObservationRecord.tracker_id==1,
            TrackingObservationRecord.source=='detection').values(x1=15, x2=35))
    with pytest.raises(ValueError, match='reproduce candidate batch'):
        evaluate(evaluator, bid, source)


def test_corrupt_persisted_batch_rejected(evaluator, svc, source):
    bid = create(svc, source)
    with SessionLocal.begin() as s:
        s.execute(update(ReIDReviewCandidate).where(ReIDReviewCandidate.batch_id==bid)
                  .values(distance_pixels=100))
    with pytest.raises(ReIDPersistenceError, match='fingerprint'):
        evaluate(evaluator, bid, source)


def test_corrupt_review_history_rejected(evaluator, svc, source):
    bid = create(svc, source)
    review(svc, bid, candidate(svc.load(bid), 1, 2))
    with SessionLocal.begin() as s:
        s.execute(update(ReIDReviewEvent).where(ReIDReviewEvent.batch_id==bid).values(sequence=2))
    with pytest.raises(ReIDPersistenceError, match='audit history'):
        evaluate(evaluator, bid, source)


def test_file_based_reference_and_raw_digest(tmp_path, evaluator, svc, source):
    bid = create(svc, source)
    ref = dataset(source).reference
    path = tmp_path / 'reference.json'
    path.write_text(json.dumps(dict(schema_version=1, reference_id=ref.reference_id,
        video_id=ref.video_id, tracking_session_id=ref.tracking_session_id,
        annotation_source='Independent synthetic labels', version='v1',
        pairs=[dict(previous_tracker_id=a, following_tracker_id=b, label=label.value)
               for a,b,label in LABELS])), encoding='utf-8')
    result = evaluator.evaluate_file(bid, path, experiment_id='experiment-998',
                                     split='development', top_ks=(1, 2, 5))
    assert result.reference_sha256 == sha256(path.read_bytes()).hexdigest()
    assert result == replace(evaluate(evaluator, bid, source), reference_sha256=result.reference_sha256)


def test_invalid_reference_file_fails_before_database(tmp_path):
    path = tmp_path / 'invalid.json'
    path.write_text('{}', encoding='utf-8')
    def no_database():
        pytest.fail('Must not open a database for an invalid reference file')
    with pytest.raises(ValueError, match='fields'):
        ReIDEvaluationService(no_database).evaluate_file(
            1, path, experiment_id='test', split='development')


@pytest.mark.parametrize('include_diagnostics', [False,True])
def test_export_includes_source_and_verifies(tmp_path, evaluator, svc, source, include_diagnostics):
    result = evaluate(evaluator, create(svc, source), source,
                      comparison_policies=(policy(),))
    out = tmp_path / 'export'
    manifest = export_evaluation_report(result, out, include_diagnostics=include_diagnostics)
    assert verify_evaluation_export(out) == manifest
    report = json.loads((out/'report.json').read_text(encoding='utf-8'))['report']
    assert report['persisted_source'] == asdict(result.persisted_source)
    assert ('diagnostics' in report['errors']) == include_diagnostics
    with (out/'summary.csv').open(encoding='utf-8-sig',newline='') as f:
        row = next(csv.DictReader(f))
    assert int(row['batch_id']) == result.persisted_source.batch_id
    assert int(row['tracking_run_id']) == source['run_id']
    assert row['batch_fingerprint'] == result.persisted_source.batch_fingerprint
    assert 'researcher-test' not in (out/'report.json').read_text(encoding='utf-8')
    with pytest.raises(FileExistsError):
        export_evaluation_report(result, out)


@pytest.mark.parametrize('changes', [
    dict(batch_id=True), dict(tracking_run_id=0), dict(detection_run_id=-1),
    dict(project_id='1'), dict(video_id=0), dict(tracking_session_id=' '),
    dict(first_frame=-1), dict(last_frame=-1), dict(frame_step=0),
    dict(last_frame=3, frame_step=2), dict(batch_fingerprint='a'*63),
])
def test_invalid_provenance(changes):
    data = dict(batch_id=1, tracking_run_id=2, detection_run_id=3, project_id=4, video_id=5,
                tracking_session_id='session', first_frame=0, last_frame=4,
                frame_step=1, batch_fingerprint='a'*64)
    with pytest.raises(ValueError, match='provenance'):
        PersistedEvaluationProvenance(**(data | changes))


def test_mismatched_report_provenance_rejected(tmp_path, evaluator, svc, source):
    result = evaluate(evaluator, create(svc, source), source)
    corrupted = replace(result, persisted_source=replace(result.persisted_source, video_id=999))
    with pytest.raises(ValueError, match='persisted evaluation source'):
        export_evaluation_report(corrupted, tmp_path / 'bad')
    assert not (tmp_path / 'bad').exists()


def test_standalone_report_export_schema_unchanged(tmp_path, evaluator, svc, source):
    result = evaluate(evaluator, create(svc, source), source)
    out = tmp_path / 'standalone'
    export_evaluation_report(replace(result, persisted_source=None), out)
    assert 'persisted_source' not in json.loads((out/'report.json').read_text(encoding='utf-8'))['report']
    with (out/'summary.csv').open(encoding='utf-8-sig',newline='') as f:
        assert 'batch_id' not in next(csv.DictReader(f))
