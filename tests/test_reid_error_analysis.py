"""Synthetic, directed continuity-pair diagnosis and replay integrity checks."""
from dataclasses import FrozenInstanceError, asdict, replace
from hashlib import sha256
import json

import pytest

from src.reid import (
    ERROR_ANALYSIS_PROTOCOL, CandidatePolicy, ContinuityPair, EvaluationReference,
    MissReason, PairOutcome, PolicyEvaluationCase, ReferenceDataset, ReferenceLabel,
    ReferencePair, TrackEndpoint, TrackKey, TrackSpan, analyze_candidate_errors,
    evaluate_candidate_policies, evaluate_candidates, generate_continuity_candidates,
)

POS, NEG, UNC = ReferenceLabel.POSITIVE, ReferenceLabel.NEGATIVE, ReferenceLabel.UNCERTAIN


def span(i, frame, time, x, y=0, video=1, session='s'):
    e = TrackEndpoint(TrackKey(video, session, i), frame, time, x, y)
    return TrackSpan(e, e)


def source():
    return tuple(span(i, i, i, x) for i, x in enumerate((0, 5, 15, 20)))


def reference(items=(), video=1, session='s'):
    return EvaluationReference('ref-v1', video, session, tuple(
        ReferencePair(ContinuityPair(TrackKey(video, session, a),
                                     TrackKey(video, session, b)), label)
        for a, b, label in items
    ))


def run(spans=None, ref=None, policy=None, **kwargs):
    spans = source() if spans is None else spans
    ref = reference() if ref is None else ref
    policy = CandidatePolicy(2, 20) if policy is None else policy
    batch = generate_continuity_candidates(spans, policy)
    return analyze_candidate_errors(batch, ref, spans=spans, scope=(1, 's'), **kwargs)


def pair_ids(row):
    return row.pair.previous.tracker_id, row.pair.following.tracker_id


def by_pair(report):
    return {pair_ids(r): r for r in report.diagnostics}


def by_reason(report):
    return {r.reason: r.count for r in report.missed_positives_by_reason}


def test_full_taxonomy_and_count_parity():
    ref = reference(((0,1,POS),(2,3,UNC),(1,2,NEG),(0,3,POS),
                     (3,0,NEG),(3,1,UNC),(1,3,NEG)))
    r = run(ref=ref)
    rows = by_pair(r)
    assert r.protocol == ERROR_ANALYSIS_PROTOCOL
    assert r.counts == evaluate_candidates(generate_continuity_candidates(source(),CandidatePolicy(2,20)),ref)
    assert (r.counts.true_positive,r.counts.false_positive,r.counts.false_negative,
            r.counts.true_negative,r.counts.uncertain_predictions,r.counts.unlabelled_predictions)==(1,2,1,1,1,1)
    assert rows[(0,1)].outcome is PairOutcome.TRUE_POSITIVE
    assert rows[(1,2)].outcome is PairOutcome.FALSE_POSITIVE
    assert rows[(0,3)].outcome is PairOutcome.FALSE_NEGATIVE
    assert rows[(3,0)].outcome is PairOutcome.TRUE_NEGATIVE
    assert rows[(2,3)].outcome is PairOutcome.UNCERTAIN_RETAINED
    assert rows[(0,2)].outcome is PairOutcome.UNLABELLED_RETAINED
    assert rows[(0,2)].reference_label is None
    assert rows[(3,1)].outcome is PairOutcome.UNCERTAIN_NOT_RETAINED
    assert r.uncertain_not_retained==1
    assert r.retained_count==5 and len(rows)==8
    assert r.false_positives_with_alternatives==2
    assert by_reason(r)[MissReason.GAP_THRESHOLD]==1
    assert sum(by_reason(r).values())==r.counts.false_negative
    assert all(x.miss_reason is None for x in rows.values() if x.outcome is not PairOutcome.FALSE_NEGATIVE)


def test_retained_order_then_sorted_missing():
    ref=reference(((3,0,NEG),(2,0,POS),(0,1,POS),(0,3,POS)))
    r=run(ref=ref)
    batch=generate_continuity_candidates(source(),CandidatePolicy(2,20))
    assert [d.candidate_id for d in r.diagnostics[:5]]==[x.candidate_id for x in batch.candidates]
    assert [d.rank for d in r.diagnostics[:5]]==list(range(1,6))
    assert [pair_ids(d) for d in r.diagnostics[5:]]==[(0,3),(2,0),(3,0)]
    assert all(d.rank is None and d.candidate_id is None for d in r.diagnostics[5:])


def test_alternative_counts_do_not_include_self():
    r=run(ref=reference(((1,2,NEG),(0,3,POS))))
    rows=by_pair(r)
    assert (rows[(1,2)].alternative_successors,rows[(1,2)].alternative_predecessors)==(1,1)
    assert (rows[(0,3)].alternative_successors,rows[(0,3)].alternative_predecessors)==(2,2)
    assert rows[(0,1)].alternative_predecessors==0
    single=run(spans=(span(0,0,0,0),span(1,1,1,1)),ref=reference(((0,1,NEG),)))
    assert single.false_positives_with_alternatives==0
    assert single.diagnostics[0].alternative_successors==single.diagnostics[0].alternative_predecessors==0


@pytest.mark.parametrize('items,reason,prev,following',[
    (((8,9,POS),),MissReason.MISSING_BOTH_SPANS,False,False),
    (((8,0,POS),),MissReason.MISSING_PREVIOUS_SPAN,False,True),
    (((0,8,POS),),MissReason.MISSING_FOLLOWING_SPAN,True,False),
])
def test_missing_sources_are_explicit(items,reason,prev,following):
    row=by_pair(run(ref=reference(items)))[items[0][:2]]
    assert row.miss_reason is reason
    assert row.previous_observed is prev and row.following_observed is following
    assert row.gap_seconds is row.frame_gap is row.distance_pixels is None
    assert row.rank is row.candidate_id is None


@pytest.mark.parametrize('a,b,reason,fg,gap,dist',[
    (span(0,1,1,0),span(1,2,1,1),MissReason.NON_POSITIVE_TIME_GAP,1,0,1),
    (span(0,2,2,0),span(1,1,1,1),MissReason.NON_POSITIVE_TIME_GAP,-1,-1,1),
    (span(0,0,0,0),span(1,3,3,1),MissReason.GAP_THRESHOLD,3,3,1),
    (span(0,5,0,0),span(1,1,3,30),MissReason.GAP_THRESHOLD,-4,3,30),
    (span(0,3,0,0),span(1,3,1,30),MissReason.NON_INCREASING_FRAME,0,1,30),
    (span(0,3,0,0),span(1,2,1,1),MissReason.NON_INCREASING_FRAME,-1,1,1),
    (span(0,0,0,0),span(1,1,1,21),MissReason.DISTANCE_THRESHOLD,1,1,21),
])
def test_primary_gate_matches_generator_order(a,b,reason,fg,gap,dist):
    row=by_pair(run((a,b),reference(((0,1,POS),))))[(0,1)]
    assert row.miss_reason is reason
    assert (row.frame_gap,row.gap_seconds,row.distance_pixels)==(fg,gap,dist)
    assert row.previous_observed and row.following_observed


def test_boundary_inclusive_and_last_to_first():
    first=span(0,0,0,100).first
    last=span(0,3,3,0).last
    a=TrackSpan(first,last)
    b=TrackSpan(span(1,5,5,20).first,span(1,7,7,100).last)
    r=run((a,b),reference(((0,1,POS),)))
    row=r.diagnostics[0]
    assert row.outcome is PairOutcome.TRUE_POSITIVE
    assert (row.frame_gap,row.gap_seconds,row.distance_pixels)==(2,2,20)
    assert row.miss_reason is None


def test_distance_overflow_remains_json_safe():
    spans=(span(0,0,0,0,0),span(1,1,1,1.7e308,1.7e308))
    r=run(spans,reference(((0,1,POS),)))
    row=r.diagnostics[0]
    assert row.miss_reason is MissReason.DISTANCE_THRESHOLD
    assert row.distance_overflow and row.distance_pixels is None
    json.dumps(asdict(r),allow_nan=False)


def test_output_cap_not_threshold_failure():
    r=run(ref=reference(((0,1,POS),(2,3,POS),(0,2,POS))),
          policy=CandidatePolicy(2,20,max_candidates=1))
    rows=by_pair(r)
    assert (r.eligible_count,r.retained_count,r.omitted_candidate_count)==(5,1,4)
    assert rows[(0,1)].outcome is PairOutcome.TRUE_POSITIVE
    for key in ((2,3),(0,2)):
        assert rows[key].miss_reason is MissReason.OUTPUT_CAP
        assert rows[key].candidate_id is rows[key].rank is None
    assert by_reason(r)[MissReason.OUTPUT_CAP]==2


def test_empty_source_and_reference():
    r=run(spans=())
    assert r.scope==(1,'s')
    assert r.counts.false_negative==0
    assert r.diagnostics==()
    assert sum(by_reason(r).values())==0


def test_empty_source_with_known_and_uncertain_pairs():
    r=run(spans=(),ref=reference(((0,1,POS),(2,3,NEG),(4,5,UNC))))
    assert r.counts.false_negative==1 and r.counts.true_negative==1
    assert r.uncertain_not_retained==1
    assert by_reason(r)[MissReason.MISSING_BOTH_SPANS]==1
    assert r.diagnostics[1].miss_reason is None
    assert r.diagnostics[2].miss_reason is None


def test_empty_reference_never_infers_negatives():
    r=run()
    assert r.counts.unlabelled_predictions==5
    assert r.counts.false_positive==0
    assert all(d.outcome is PairOutcome.UNLABELLED_RETAINED for d in r.diagnostics)


def test_uncertain_removed_by_cap_not_false_negative():
    r=run(ref=reference(((2,3,UNC),)),policy=CandidatePolicy(2,20,max_candidates=1))
    row=by_pair(r)[(2,3)]
    assert row.outcome is PairOutcome.UNCERTAIN_NOT_RETAINED
    assert row.miss_reason is None and r.counts.false_negative==0


def test_duplicate_spans_exact_replay():
    spans=source()+source()[:1]
    r=run(spans)
    assert (r.input_count,r.unique_track_count)==(5,4)
    assert r.retained_count==5


def test_replay_rejects_missing_duplicates_and_changed_evidence():
    spans=source()
    batch=generate_continuity_candidates(spans,CandidatePolicy(2,20))
    with pytest.raises(ValueError,match='reproduce'):
        analyze_candidate_errors(batch,reference(),spans=spans+spans[:1],scope=(1,'s'))
    changed=span(0,0,0,1)
    with pytest.raises(ValueError,match='reproduce'):
        analyze_candidate_errors(batch,reference(),spans=(changed,)+spans[1:],scope=(1,'s'))


def test_replay_rejects_omitted_input_span():
    batch=generate_continuity_candidates(source(),CandidatePolicy(2,20))
    with pytest.raises(ValueError,match='reproduce'):
        analyze_candidate_errors(batch,reference(),spans=source()[:3],scope=(1,'s'))


def test_replay_rejects_conflicting_duplicate():
    spans=source()
    batch=generate_continuity_candidates(spans,CandidatePolicy(2,20))
    with pytest.raises(ValueError,match='Conflicting'):
        analyze_candidate_errors(batch,reference(),spans=spans+(span(0,0,0,4),),scope=(1,'s'))


@pytest.mark.parametrize('scope',[None,[1,'s'],(True,'s'),(0,'s'),(1,''),(1,'other'),(2,'s'),(1,)])
def test_bad_scope_even_empty_batch(scope):
    batch=generate_continuity_candidates((),CandidatePolicy(2,20))
    with pytest.raises(ValueError,match='scope'):
        analyze_candidate_errors(batch,reference(),spans=(),scope=scope)


def test_cross_scope_source_and_batch_rejected():
    spans=(span(0,0,0,0,video=2),span(1,1,1,1,video=2))
    batch=generate_continuity_candidates(spans,CandidatePolicy(2,20))
    with pytest.raises(ValueError,match='scope'):
        analyze_candidate_errors(batch,reference(),spans=spans,scope=(1,'s'))
    with pytest.raises(ValueError,match='scope'):
        analyze_candidate_errors(batch,reference(),spans=source(),scope=(1,'s'))


@pytest.mark.parametrize('value',[None,[],[span(0,0,0,0)],(None,)])
def test_invalid_source(value):
    batch=generate_continuity_candidates((),CandidatePolicy(2,20))
    with pytest.raises(ValueError):
        analyze_candidate_errors(batch,reference(),spans=value,scope=(1,'s'))


def test_invalid_reference_or_batch():
    with pytest.raises(ValueError,match='Reference'):
        analyze_candidate_errors(None,None,spans=(),scope=(1,'s'))
    with pytest.raises(ValueError,match='Batch'):
        analyze_candidate_errors(None,reference(),spans=(),scope=(1,'s'))


@pytest.mark.parametrize('tamper', ['protocol','rank','id','status','counts','order','scope'])
def test_malformed_or_nonreproducible_batch(tamper):
    batch=generate_continuity_candidates(source(),CandidatePolicy(2,20))
    rows=batch.candidates
    if tamper=='protocol':
        bad=replace(batch,protocol='bad')
    elif tamper=='rank':
        bad=replace(batch,candidates=(replace(rows[0],rank=True),)+rows[1:])
    elif tamper=='id':
        bad=replace(batch,candidates=(replace(rows[0],candidate_id='bad'),)+rows[1:])
    elif tamper=='status':
        bad=replace(batch,candidates=(replace(rows[0],proposal=replace(rows[0].proposal,status='approved')),)+rows[1:])
    elif tamper=='counts':
        bad=replace(batch,pair_checks=batch.pair_checks+1)
    elif tamper=='order':
        bad=replace(batch,candidates=(replace(rows[1],rank=1),replace(rows[0],rank=2))+rows[2:])
    else:
        bad=generate_continuity_candidates((span(0,0,0,0,session='other'),span(1,1,1,1,session='other')),batch.policy)
    with pytest.raises(ValueError):
        analyze_candidate_errors(bad,reference(),spans=source(),scope=(1,'s'))


@pytest.mark.parametrize('budget',[0,-1,True,1.0,None,100001])
def test_invalid_row_budget(budget):
    with pytest.raises(ValueError,match='budget'):
        run(max_diagnostic_rows=budget)


def test_row_budget_union_and_exact_fit():
    # Separate inputs fit but their union does not.
    ref=reference(((0,3,POS),(3,0,NEG)))
    with pytest.raises(ValueError,match='budget'):
        run(ref=ref,max_diagnostic_rows=6)
    assert len(run(ref=ref,max_diagnostic_rows=7).diagnostics)==7
    with pytest.raises(ValueError,match='budget'):
        run(max_diagnostic_rows=4)
    with pytest.raises(ValueError,match='budget'):
        run(spans=(),ref=ref,max_diagnostic_rows=1)


def test_source_input_limit():
    batch=generate_continuity_candidates((),CandidatePolicy(2,20,max_input_spans=1))
    with pytest.raises(ValueError,match='Input span limit'):
        analyze_candidate_errors(batch,reference(),spans=source(),scope=(1,'s'))


def test_order_invariant_reference_and_order_sensitive_source_fingerprints():
    ref=reference(((0,1,POS),(1,2,NEG)))
    r=run(ref=ref)
    reordered=run(ref=replace(ref,pairs=ref.pairs[::-1]))
    assert r==reordered
    changed=run(ref=reference(((0,1,NEG),(1,2,NEG))))
    assert changed.reference_content_sha256!=r.reference_content_sha256
    rev=run(spans=source()[::-1],ref=ref)
    assert rev.spans_sha256!=r.spans_sha256
    assert rev.diagnostics==r.diagnostics


def test_fingerprint_matches_policy_evaluation():
    ref=reference(((0,1,POS),))
    d=ReferenceDataset(ref,'synthetic','v1',sha256(b'example').hexdigest())
    cases=(PolicyEvaluationCase((1,'s'),'development',d,source()),)
    policy=CandidatePolicy(2,20)
    p=evaluate_candidate_policies(cases,(policy,))
    r=run(ref=ref,policy=policy)
    assert r.spans_sha256==p.cases[0].spans_sha256


def test_deterministic_serializable_and_immutable():
    spans=source()
    ref=reference(((0,1,POS),(0,3,POS)))
    batch=generate_continuity_candidates(spans,CandidatePolicy(2,20))
    before=asdict(batch),asdict(ref),tuple(asdict(s) for s in spans)
    r=analyze_candidate_errors(batch,ref,spans=spans,scope=(1,'s'))
    assert r==analyze_candidate_errors(batch,ref,spans=spans,scope=(1,'s'))
    assert before==(asdict(batch),asdict(ref),tuple(asdict(s) for s in spans))
    with pytest.raises(FrozenInstanceError):
        r.retained_count=0
    with pytest.raises(FrozenInstanceError):
        r.diagnostics[0].rank=0
    decoded=json.loads(json.dumps(asdict(r),allow_nan=False))
    assert decoded['protocol']==ERROR_ANALYSIS_PROTOCOL
    assert decoded['diagnostics'][0]['outcome']=='true_positive'
