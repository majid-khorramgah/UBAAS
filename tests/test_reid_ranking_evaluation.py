"""Synthetic ranking tests; no model weights or database required."""
from dataclasses import FrozenInstanceError, asdict, replace
import json

import pytest

from src.reid import (
    CandidatePolicy, CandidateRankingEvaluation, ContinuityPair,
    EvaluationReference, RANKING_EVALUATION_PROTOCOL, RankingAtK,
    ReferenceLabel, ReferencePair, TrackEndpoint, TrackKey, TrackSpan,
    calculate_evaluation_metrics, evaluate_candidate_ranking,
    evaluate_candidates, generate_continuity_candidates, load_reference_dataset,
)

POS = ReferenceLabel.POSITIVE
NEG = ReferenceLabel.NEGATIVE
UNC = ReferenceLabel.UNCERTAIN


def make_batch(*, n=5, cap=1000, video=1, session='s'):
    spans = []
    for i in range(n):
        e = TrackEndpoint(TrackKey(video, session, i), i, float(i), 10, 10)
        spans.append(TrackSpan(e, e))
    return generate_continuity_candidates(spans, CandidatePolicy(1, 20, max_candidates=cap))


def make_reference(*items, video=1, session='s'):
    return EvaluationReference('independent-v1', video, session, tuple(
        ReferencePair(ContinuityPair(TrackKey(video, session, a),
                                     TrackKey(video, session, b)), label)
        for a, b, label in items
    ))


def mixed_reference():
    # Rank 1 uncertain, rank 2 positive, rank 3 unlabelled, rank 4 negative.
    # A deliberately missed known positive is also in the reference.
    return make_reference((0, 1, UNC), (1, 2, POS), (3, 4, NEG), (0, 4, POS))


def test_original_rank_prefixes_and_bounds():
    r = evaluate_candidate_ranking(make_batch(), mixed_reference(), top_ks=(1, 2, 3, 4))
    assert isinstance(r, CandidateRankingEvaluation)
    assert all(isinstance(row, RankingAtK) for row in r.at_k)
    assert r.protocol == RANKING_EVALUATION_PROTOCOL
    assert r.first_known_positive_rank == 2
    assert r.at_k == (
        RankingAtK(1, 1, 0, 0, 1, 0, 2, None, 0.0, 0.0, 0.0, 1.0),
        RankingAtK(2, 2, 1, 0, 1, 0, 1, 1.0, 0.5, 0.5, 0.5, 1.0),
        RankingAtK(3, 3, 1, 0, 1, 1, 1, 1.0, 0.5, 1/3, 1/3, 1.0),
        RankingAtK(4, 4, 1, 1, 1, 1, 1, 0.5, 0.5, 0.5, 0.25, 0.75),
    )


def test_metadata_and_default_cutoffs():
    b = make_batch()
    r = evaluate_candidate_ranking(b, mixed_reference())
    assert (r.reference_id, r.video_id, r.tracking_session_id) == ('independent-v1', 1, 's')
    assert r.candidate_protocol == b.protocol
    assert (r.retained_count, r.eligible_count, r.omitted_candidate_count) == (4, 4, 0)
    assert (r.reference_positive_count, r.reference_negative_count, r.reference_uncertain_count) == (2, 1, 1)
    assert tuple(x.k for x in r.at_k) == (1, 5, 10)
    assert tuple(x.retrieved_count for x in r.at_k) == (1, 4, 4)
    assert tuple(x.shortfall for x in r.at_k) == (0, 1, 6)


def test_output_cap_not_unlimited_recall():
    b = make_batch(cap=2)
    ref = make_reference((1, 2, POS), (2, 3, POS), (3, 4, POS))
    r = evaluate_candidate_ranking(b, ref, top_ks=(1, 2, 20))
    assert (r.eligible_count, r.retained_count, r.omitted_candidate_count) == (4, 2, 2)
    assert [row.recall_at_k for row in r.at_k] == [0, 1/3, 1/3]
    assert r.at_k[-1].missed_reference_positives == 2
    assert r.at_k[-1].retrieved_count == 2
    assert r.at_k[-1].shortfall == 18


def test_whole_queue_agrees_with_existing_evaluator():
    b, ref = make_batch(), mixed_reference()
    old = evaluate_candidates(b, ref)
    metrics = calculate_evaluation_metrics(old)
    row = evaluate_candidate_ranking(b, ref, top_ks=(100,)).at_k[0]
    assert (row.true_positive, row.false_positive, row.missed_reference_positives,
            row.uncertain_predictions, row.unlabelled_predictions) == (
        old.true_positive, old.false_positive, old.false_negative,
        old.uncertain_predictions, old.unlabelled_predictions)
    assert row.judged_precision == metrics.precision
    assert row.recall_at_k == metrics.recall
    assert row.labelled_prediction_coverage == metrics.labelled_prediction_coverage


@pytest.mark.parametrize('ks', [(), (0,), (-1,), (True,), (1.0,), ('1',), (1, 1),
                                (5, 1), [1, 5], None, 5, tuple(range(1, 1002))])
def test_invalid_cutoffs(ks):
    with pytest.raises(ValueError, match='cutoffs'):
        evaluate_candidate_ranking(make_batch(), mixed_reference(), top_ks=ks)


def test_many_and_large_cutoffs():
    ks = tuple(range(1, 1000)) + (10**20,)
    r = evaluate_candidate_ranking(make_batch(), mixed_reference(), top_ks=ks)
    assert len(r.at_k) == 1000
    assert r.at_k[-1].retrieved_count == 4


def test_first_known_positive_beyond_requested_cutoff():
    r = evaluate_candidate_ranking(make_batch(), mixed_reference(), top_ks=(1,))
    assert r.at_k[0].true_positive == 0
    assert r.first_known_positive_rank == 2


def test_first_known_positive_omitted_by_cap():
    r = evaluate_candidate_ranking(make_batch(cap=1), mixed_reference())
    assert r.first_known_positive_rank is None


def test_directed_pair_not_undirected():
    r = evaluate_candidate_ranking(make_batch(n=2), make_reference((1, 0, POS)))
    row = r.at_k[0]
    assert (row.true_positive, row.unlabelled_predictions, row.recall_at_k) == (0, 1, 0)
    assert r.first_known_positive_rank is None


@pytest.mark.parametrize('ref', [
    make_reference(),
    make_reference((0, 1, UNC), (1, 2, UNC), (2, 3, UNC), (3, 4, UNC)),
])
def test_no_definite_labels(ref):
    row = evaluate_candidate_ranking(make_batch(), ref, top_ks=(4,)).at_k[0]
    assert row.judged_precision is None
    assert row.recall_at_k is None
    assert row.labelled_prediction_coverage == 0
    assert (row.precision_lower_bound, row.precision_upper_bound) == (0, 1)


def test_all_negative():
    ref = make_reference(*((i, i + 1, NEG) for i in range(4)))
    row = evaluate_candidate_ranking(make_batch(), ref, top_ks=(4,)).at_k[0]
    assert (row.judged_precision, row.recall_at_k, row.labelled_prediction_coverage) == (0, None, 1)
    assert row.precision_lower_bound == row.precision_upper_bound == 0


def test_all_positive():
    ref = make_reference(*((i, i + 1, POS) for i in range(4)))
    r = evaluate_candidate_ranking(make_batch(), ref, top_ks=(1, 4))
    assert r.first_known_positive_rank == 1
    row = r.at_k[-1]
    assert row.judged_precision == row.recall_at_k == row.labelled_prediction_coverage == 1
    assert row.precision_lower_bound == row.precision_upper_bound == 1


@pytest.mark.parametrize('n', [0, 1])
def test_empty_batch_requires_explicit_scope(n):
    b = make_batch(n=n)
    with pytest.raises(ValueError, match='scope required'):
        evaluate_candidate_ranking(b, mixed_reference())
    r = evaluate_candidate_ranking(b, mixed_reference(), scope=(1, 's'))
    assert r.first_known_positive_rank is None
    assert all(x.retrieved_count == 0 and x.recall_at_k == 0 and x.missed_reference_positives == 2
               and x.judged_precision is None and x.labelled_prediction_coverage is None
               and x.precision_lower_bound is None and x.precision_upper_bound is None for x in r.at_k)


def test_empty_batch_and_reference():
    row = evaluate_candidate_ranking(make_batch(n=0), make_reference(), scope=(1, 's')).at_k[0]
    assert row.recall_at_k is None
    assert row.shortfall == 1


@pytest.mark.parametrize('scope', [(2, 's'), (1, 'other'), (True, 's'), ('1', 's'),
                                   (1, ''), (1,), [1, 's'], 's'])
def test_bad_explicit_scope(scope):
    with pytest.raises(ValueError, match='scope'):
        evaluate_candidate_ranking(make_batch(n=0), mixed_reference(), scope=scope)


@pytest.mark.parametrize('b', [make_batch(video=2), make_batch(session='other')])
def test_nonempty_wrong_scope(b):
    with pytest.raises(ValueError, match='scope'):
        evaluate_candidate_ranking(b, mixed_reference(), scope=(1, 's'))


def test_explicit_scope_nonempty():
    b, ref = make_batch(), mixed_reference()
    assert evaluate_candidate_ranking(b, ref, scope=(1, 's')) == evaluate_candidate_ranking(b, ref)
    with pytest.raises(ValueError, match='scope'):
        evaluate_candidate_ranking(b, ref, scope=(1, 'other'))


@pytest.mark.parametrize('kind', ['protocol', 'rank', 'id', 'duplicate', 'order', 'counts', 'status', 'list'])
def test_bad_batch(kind):
    b = make_batch()
    a, z = b.candidates[0], b.candidates[1]
    if kind == 'protocol':
        b = replace(b, protocol='unknown')
    elif kind == 'rank':
        b = replace(b, candidates=(replace(a, rank=True), *b.candidates[1:]))
    elif kind == 'id':
        b = replace(b, candidates=(replace(a, candidate_id='fake'), *b.candidates[1:]))
    elif kind == 'duplicate':
        b = replace(b, candidates=(a, replace(a, rank=2), *b.candidates[2:]))
    elif kind == 'order':
        b = replace(b, candidates=(replace(z, rank=1), replace(a, rank=2), *b.candidates[2:]))
    elif kind == 'counts':
        b = replace(b, eligible_count=99)
    elif kind == 'status':
        b = replace(b, candidates=(replace(a, proposal=replace(a.proposal, status='approved')),
                                   *b.candidates[1:]))
    else:
        b = replace(b, candidates=list(b.candidates))
    with pytest.raises(ValueError):
        evaluate_candidate_ranking(b, mixed_reference())


@pytest.mark.parametrize('b,ref', [(None, mixed_reference()), (make_batch(), None)])
def test_wrong_argument_types(b, ref):
    with pytest.raises(ValueError):
        evaluate_candidate_ranking(b, ref)


def test_immutable_deterministic_and_json_serializable():
    b, ref = make_batch(), mixed_reference()
    before = asdict(b), asdict(ref)
    r = evaluate_candidate_ranking(b, ref)
    assert r == evaluate_candidate_ranking(b, ref)
    assert before == (asdict(b), asdict(ref))
    with pytest.raises(FrozenInstanceError):
        r.reference_id = 'changed'
    with pytest.raises(FrozenInstanceError):
        r.at_k[0].k = 3
    decoded = json.loads(json.dumps(asdict(r), allow_nan=False))
    assert decoded['at_k'][0]['judged_precision'] is None
    assert decoded['first_known_positive_rank'] == 2


def test_recall_monotonic_and_precision_within_bounds():
    rows = evaluate_candidate_ranking(make_batch(), mixed_reference(), top_ks=(1, 2, 3, 4, 5)).at_k
    assert [row.recall_at_k for row in rows] == sorted(row.recall_at_k for row in rows)
    for row in rows:
        assert row.true_positive + row.false_positive + row.uncertain_predictions + row.unlabelled_predictions == row.retrieved_count
        assert 0 <= row.precision_lower_bound <= row.precision_upper_bound <= 1
        if row.judged_precision is not None:
            assert row.precision_lower_bound <= row.judged_precision <= row.precision_upper_bound


def test_versioned_reference_json_integration():
    from pathlib import Path
    dataset = load_reference_dataset(
        Path(__file__).resolve().parents[1] / 'docs/examples/reid_reference_dataset.example.json'
    )
    r = evaluate_candidate_ranking(make_batch(n=3), dataset.reference, top_ks=(1, 2))
    assert r.reference_id == 'synthetic-reference'
    assert r.at_k[0].recall_at_k == 1
    assert r.at_k[1].judged_precision == 0.5
    assert r.at_k[1].labelled_prediction_coverage == 1
    assert r.reference_uncertain_count == 1
