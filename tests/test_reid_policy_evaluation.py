"""Synthetic threshold experiments on fixed, independent labelled spans."""
from dataclasses import FrozenInstanceError, asdict, replace
from hashlib import sha256
import json
from pathlib import Path

import pytest

from src.reid import (
    CandidatePolicy, ContinuityPair, EvaluationReference, MacroMetric,
    POLICY_EVALUATION_PROTOCOL, PolicyEvaluationCase, ReferenceDataset,
    ReferenceLabel, ReferencePair, TrackEndpoint, TrackKey, TrackSpan,
    build_candidate_policy_grid, evaluate_candidate_policies, evaluate_candidates,
    generate_continuity_candidates, load_reference_dataset, select_candidate_policy,
)

POS, NEG, UNC = ReferenceLabel.POSITIVE, ReferenceLabel.NEGATIVE, ReferenceLabel.UNCERTAIN


def case(video=1, session='s', split='development', labels=None, points=None):
    if points is None:
        points = ((0, 0), (1, 5), (2, 15), (3, 20))
    if labels is None:
        # Directed pairs: two positive, one negative, one uncertain.
        labels = ((0, 1, POS), (1, 2, NEG), (0, 2, POS), (2, 3, UNC))
    spans = []
    for i, (time, x) in enumerate(points):
        e = TrackEndpoint(TrackKey(video, session, i), i, time, x, 0)
        spans.append(TrackSpan(e, e))
    reference = EvaluationReference(f'ref-{video}', video, session, tuple(
        ReferencePair(ContinuityPair(TrackKey(video, session, a),
                                     TrackKey(video, session, b)), label)
        for a, b, label in labels))
    return PolicyEvaluationCase((video, session), split,
                                ReferenceDataset(reference, 'synthetic independent fixture',
                                                 'v1', sha256(str(video).encode()).hexdigest()),
                                tuple(spans))


def evaluate(cases=None, policies=None, **kwargs):
    if cases is None:
        cases = (case(),)
    if policies is None:
        policies = build_candidate_policy_grid((1, 2), (5, 20))
    return evaluate_candidate_policies(cases, policies, **kwargs)


def test_grid_sorted_and_cartesian():
    grid = build_candidate_policy_grid((2, 1), (20, 5), max_candidates=4)
    assert [(p.max_gap_seconds, p.max_distance_pixels) for p in grid] == [
        (1, 5), (1, 20), (2, 5), (2, 20)]
    assert all(p.max_candidates == 4 for p in grid)


@pytest.mark.parametrize('g,d', [
    ((), (1,)), ((1,), ()), ([1], (1,)), ((1,), [1]),
    ((1, 1.0), (1,)), ((1,), (2, 2)), ((0,), (1,)), ((-1,), (1,)),
    ((True,), (1,)), ((1,), (float('inf'),)), ((float('nan'),), (1,)),
    ((1,), ('3',)), (tuple(range(1, 102)), (1,)),
])
def test_invalid_grid(g, d):
    with pytest.raises(ValueError):
        build_candidate_policy_grid(g, d)


@pytest.mark.parametrize('kwargs', [
    {'max_input_spans': 0}, {'max_pair_checks': False}, {'max_candidates': 1.5}
])
def test_invalid_grid_budget(kwargs):
    with pytest.raises(ValueError):
        build_candidate_policy_grid((1,), (1,), **kwargs)


def test_thresholds_regenerate_and_exact_counts():
    r = evaluate()
    assert r.protocol == POLICY_EVALUATION_PROTOCOL
    assert r.split == 'development'
    narrow, wider_distance, wider_gap, broad = r.trials
    assert (narrow.retained_count, wider_distance.retained_count,
            wider_gap.retained_count, broad.retained_count) == (2, 3, 2, 5)
    assert narrow.pooled_counts.true_positive == 1
    assert narrow.pooled_counts.false_positive == 0
    assert narrow.pooled_counts.uncertain_predictions == 1
    assert narrow.pooled_counts.false_negative == 1
    assert narrow.pooled_metrics.precision == 1
    assert narrow.pooled_metrics.recall == .5
    assert narrow.precision_lower_bound == .5
    assert narrow.precision_upper_bound == 1
    assert broad.pooled_counts.true_positive == 2
    assert broad.pooled_counts.false_positive == 1
    assert broad.pooled_counts.unlabelled_predictions == 1
    assert broad.pooled_counts.uncertain_predictions == 1
    assert broad.pooled_metrics.recall == 1
    assert broad.precision_lower_bound == .4
    assert broad.precision_upper_bound == .8
    assert r.total_pair_checks == sum(t.pair_checks for t in r.trials)
    assert broad.cases[0].ranking.at_k[0].true_positive == 1


def test_consistency_with_existing_evaluator():
    c = case()
    r = evaluate((c,))
    for trial in r.trials:
        batch = generate_continuity_candidates(c.spans, trial.policy)
        assert trial.pooled_counts == evaluate_candidates(batch, c.dataset.reference)
        assert trial.retained_count == len(batch.candidates)


def test_cap_reports_true_omissions_and_missed_positives():
    r = evaluate(policies=(CandidatePolicy(2, 20, max_candidates=1),))
    t = r.trials[0]
    assert (t.eligible_count, t.retained_count, t.omitted_candidate_count) == (5, 1, 4)
    assert t.pooled_metrics.recall == .5
    assert t.cases[0].ranking.at_k[-1].retrieved_count == 1


def test_pooled_vs_macro_video_weight():
    first = case()
    second = case(2, labels=((0, 1, NEG),), points=((0, 0), (1, 5)))
    r = evaluate((first, second), (CandidatePolicy(2, 20),))
    t = r.trials[0]
    assert t.pooled_metrics.precision == .5  # TP=2, FP=2
    assert t.macro_precision.mean == pytest.approx((2/3 + 0)/2)
    assert t.macro_precision.defined_cases == 2
    assert t.macro_recall == MacroMetric(1, 1)
    assert t.retained_count == 6
    assert t.pooled_metrics.labelled_prediction_coverage == 4/6


def test_undefined_metrics_and_empty_case():
    c = case(labels=(), points=())
    r = evaluate((c,), (CandidatePolicy(1, 1),))
    t = r.trials[0]
    assert t.pooled_metrics.precision is None
    assert t.pooled_metrics.recall is None
    assert t.precision_lower_bound is None
    assert t.macro_recall == MacroMetric(None, 0)
    assert t.cases[0].ranking.video_id == 1
    assert t.cases[0].ranking.retained_count == 0
    assert select_candidate_policy(r, min_recall=0, min_precision_lower_bound=0,
                                   min_labelled_coverage=0) is None


def test_deterministic_metadata_json_and_inputs_immutable():
    c1, c2 = case(1), case(2)
    before = asdict(c1), asdict(c2)
    policies = build_candidate_policy_grid((2, 1), (20, 5))
    a = evaluate((c2, c1), policies[::-1])
    b = evaluate((c1, c2), policies)
    assert a == b
    assert before == (asdict(c1), asdict(c2))
    assert a.cases[0].reference_sha256 == c1.dataset.sha256
    assert a.cases[0].reference_version == 'v1'
    assert len(a.cases[0].spans_sha256) == 64
    assert json.loads(json.dumps(asdict(a), allow_nan=False))['protocol'] == POLICY_EVALUATION_PROTOCOL
    with pytest.raises(FrozenInstanceError):
        a.split = 'test'
    with pytest.raises(FrozenInstanceError):
        a.trials[0].retained_count = 123


def test_source_fingerprint_changes_with_evidence():
    c = case()
    d = replace(c, spans=c.spans[::-1])
    assert evaluate((c,)).cases[0].spans_sha256 != evaluate((d,)).cases[0].spans_sha256
    assert evaluate((c,)).trials == evaluate((d,)).trials


@pytest.mark.parametrize('split', ['test', 'holdout', '', None, 'Development'])
def test_reject_test_and_other_splits(split):
    with pytest.raises(ValueError, match='split'):
        case(split=split)


def test_validation_split_supported():
    assert evaluate((case(split='validation'),)).split == 'validation'


def test_duplicate_video_and_split_mixing_rejected():
    with pytest.raises(ValueError, match='one source session per video'):
        evaluate((case(), case(session='alternative')))
    with pytest.raises(ValueError, match='mix'):
        evaluate((case(), case(2, split='validation')))


@pytest.mark.parametrize('scope', [(2,'s'), (True,'s'), (1,''), [1,'s'], (1,), (1,'other')])
def test_invalid_case_scope(scope):
    with pytest.raises(ValueError, match='scope'):
        replace(case(), scope=scope)


@pytest.mark.parametrize('field,value', [
    ('sha256', 'bad'), ('annotation_source', ' '), ('version', ''), ('reference', None)
])
def test_invalid_dataset_metadata(field, value):
    c = case()
    with pytest.raises(ValueError, match='dataset'):
        replace(c, dataset=replace(c.dataset, **{field:value}))


def test_missing_reference_track_rejected():
    c = case()
    with pytest.raises(ValueError, match='missing'):
        replace(c, spans=c.spans[:2])


def test_bad_span_type_and_mixed_scope_rejected():
    c = case()
    with pytest.raises(ValueError, match='immutable'):
        replace(c, spans=list(c.spans))
    with pytest.raises(ValueError, match='TrackSpan'):
        replace(c, spans=c.spans + (None,))
    with pytest.raises(ValueError, match='scope'):
        replace(c, spans=c.spans + (case(2).spans[0],))


def test_duplicate_spans_counted_and_conflict_rejected():
    c=case()
    repeated=replace(c, spans=c.spans+c.spans[:1])
    t=evaluate((repeated,)).trials[0].cases[0]
    assert (t.input_count,t.unique_track_count)==(5,4)
    changed=replace(c.spans[0].first,x=55)
    with pytest.raises(ValueError, match='Conflicting'):
        replace(c, spans=c.spans+(TrackSpan(changed,changed),))


@pytest.mark.parametrize('policies', [
    (), [], (None,), (CandidatePolicy(1,5),CandidatePolicy(1,5)),
    (CandidatePolicy(1,5,max_candidates=1),CandidatePolicy(2,5,max_candidates=2)),
    (CandidatePolicy(1,5,max_pair_checks=1),CandidatePolicy(2,5,max_pair_checks=2)),
    (CandidatePolicy(1,5,max_input_spans=1),CandidatePolicy(2,5,max_input_spans=2)),
])
def test_bad_policy_lists_or_noncomparable_budgets(policies):
    with pytest.raises(ValueError):
        evaluate(policies=policies)


@pytest.mark.parametrize('cases', [(), [], (None,)])
def test_bad_case_lists(cases):
    with pytest.raises(ValueError):
        evaluate(cases=cases)


@pytest.mark.parametrize('ks', [(), (0,), (1, 1), (2, 1), (True,), [1], None])
def test_invalid_cutoffs(ks):
    with pytest.raises(ValueError, match='cutoffs'):
        evaluate(top_ks=ks)


def test_input_pair_and_total_budget_fail_closed():
    with pytest.raises(ValueError, match='Input span limit'):
        evaluate(policies=(CandidatePolicy(2, 20, max_input_spans=2),))
    with pytest.raises(ValueError, match='pair budget'):
        evaluate(policies=(CandidatePolicy(2, 20, max_pair_checks=1),))
    with pytest.raises(ValueError, match='Total pair-check budget'):
        evaluate(max_total_pair_checks=4)
    # Exactly one completed scan fits; a further run cannot start.
    with pytest.raises(ValueError, match='budget exhausted'):
        evaluate(max_total_pair_checks=3)
    r = evaluate(policies=(CandidatePolicy(2,20),),max_total_pair_checks=5)
    assert r.total_pair_checks == 5


@pytest.mark.parametrize('budget',[0,-1,True,1.0,None])
def test_invalid_total_budget(budget):
    with pytest.raises(ValueError, match='budget'):
        evaluate(max_total_pair_checks=budget)


def test_many_case_policy_combinations_rejected():
    cases=tuple(case(i) for i in range(1,12))
    policies=build_candidate_policy_grid(tuple(range(1,11)),tuple(range(1,11)))
    with pytest.raises(ValueError, match='evaluation limit'):
        evaluate(cases,policies)


def test_ranking_summary_budget():
    cases=tuple(case(i) for i in range(1,11))
    policies=build_candidate_policy_grid(tuple(range(1,11)),tuple(range(1,11)))
    with pytest.raises(ValueError, match='summary limit'):
        evaluate(cases,policies,top_ks=tuple(range(1,102)))


def test_explicit_selection_tradeoff_and_no_feasible_result():
    r = evaluate()
    narrow = select_candidate_policy(r,min_recall=.5,min_precision_lower_bound=.5,
                                     min_labelled_coverage=.5)
    assert narrow.policy == CandidatePolicy(1,5)
    broad = select_candidate_policy(r,min_recall=1,min_precision_lower_bound=.4,
                                    min_labelled_coverage=.5)
    assert broad.policy == CandidatePolicy(2,20)
    assert select_candidate_policy(r,min_recall=1,min_precision_lower_bound=.9,
                                   min_labelled_coverage=1) is None


@pytest.mark.parametrize('bad', [True,-.1,1.1,float('nan'),float('inf'),'1',None,10**1000])
def test_invalid_selection_criteria(bad):
    with pytest.raises(ValueError,match='minima'):
        select_candidate_policy(evaluate(),min_recall=bad,min_precision_lower_bound=0,
                               min_labelled_coverage=0)


def test_selection_tie_break_deterministic():
    c=case(labels=((0,1,POS),),points=((0,0),(1,1)))
    r=evaluate((c,))
    assert select_candidate_policy(r,min_recall=1,min_precision_lower_bound=1,
                                   min_labelled_coverage=1).policy == CandidatePolicy(1,5)


def test_versioned_reference_file_integration():
    dataset=load_reference_dataset(Path(__file__).resolve().parents[1] /
                                   'docs/examples/reid_reference_dataset.example.json')
    c=case()
    c=PolicyEvaluationCase(c.scope,'development',dataset,c.spans)
    result=evaluate((c,))
    assert result.cases[0].reference_sha256==dataset.sha256
    assert result.cases[0].reference_id==dataset.reference.reference_id
