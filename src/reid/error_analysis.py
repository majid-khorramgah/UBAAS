"""Read-only, evidence-based diagnosis of local continuity candidate errors."""
from collections import Counter
from dataclasses import dataclass
from enum import Enum
from hashlib import sha256
import json
from math import hypot, isfinite

from .candidate_batch import CandidateBatch, CandidatePolicy, TrackSpan, generate_continuity_candidates
from .evaluation import (ContinuityPair, EvaluationCounts, EvaluationReference,
                         ReferenceLabel, evaluate_candidates)
from .review import _validate_batch

ERROR_ANALYSIS_PROTOCOL = 'ubaas-local-continuity-error-analysis-v1'
MAX_DIAGNOSTIC_ROWS = 100_000


class PairOutcome(str, Enum):
    TRUE_POSITIVE = 'true_positive'
    FALSE_POSITIVE = 'false_positive'
    FALSE_NEGATIVE = 'false_negative'
    TRUE_NEGATIVE = 'true_negative'
    UNCERTAIN_RETAINED = 'uncertain_retained'
    UNLABELLED_RETAINED = 'unlabelled_retained'
    UNCERTAIN_NOT_RETAINED = 'uncertain_not_retained'


class MissReason(str, Enum):
    MISSING_BOTH_SPANS = 'missing_both_spans'
    MISSING_PREVIOUS_SPAN = 'missing_previous_span'
    MISSING_FOLLOWING_SPAN = 'missing_following_span'
    NON_POSITIVE_TIME_GAP = 'non_positive_time_gap'
    GAP_THRESHOLD = 'gap_threshold'
    NON_INCREASING_FRAME = 'non_increasing_frame'
    DISTANCE_THRESHOLD = 'distance_threshold'
    OUTPUT_CAP = 'output_cap'


@dataclass(frozen=True)
class PairDiagnostic:
    pair: ContinuityPair
    reference_label: ReferenceLabel | None
    outcome: PairOutcome
    rank: int | None
    candidate_id: str | None
    previous_observed: bool
    following_observed: bool
    frame_gap: int | None
    gap_seconds: float | None
    distance_pixels: float | None
    distance_overflow: bool
    miss_reason: MissReason | None
    alternative_successors: int
    alternative_predecessors: int


@dataclass(frozen=True)
class MissReasonCount:
    reason: MissReason
    count: int


@dataclass(frozen=True)
class ErrorAnalysisReport:
    reference_id: str
    scope: tuple[int, str]
    reference_content_sha256: str
    spans_sha256: str
    policy: CandidatePolicy
    candidate_protocol: str
    input_count: int
    unique_track_count: int
    pair_checks: int
    eligible_count: int
    retained_count: int
    omitted_candidate_count: int
    counts: EvaluationCounts
    uncertain_not_retained: int
    false_positives_with_alternatives: int
    missed_positives_by_reason: tuple[MissReasonCount, ...]
    diagnostics: tuple[PairDiagnostic, ...]
    protocol: str = ERROR_ANALYSIS_PROTOCOL


def _digest(payload):
    return sha256(json.dumps(payload, ensure_ascii=True, separators=(',', ':'),
                             allow_nan=False).encode('ascii')).hexdigest()


def _scope_ok(scope):
    return (isinstance(scope, tuple) and len(scope) == 2
            and type(scope[0]) is int and scope[0] >= 1
            and isinstance(scope[1], str) and bool(scope[1].strip()))


def _span_digest(scope, spans):
    def endpoint(e):
        return [e.key.tracker_id, e.frame_index, e.timestamp.as_integer_ratio(),
                e.x.as_integer_ratio(), e.y.as_integer_ratio()]
    # Same ordered-span fingerprint as Phase 9.9.5.
    return _digest([scope, [[endpoint(s.first), endpoint(s.last)] for s in spans]])


def _reference_digest(reference):
    # A canonical semantic digest, NOT the original reference file digest.
    pairs = sorted((item.pair.previous.tracker_id, item.pair.following.tracker_id,
                    item.label.value) for item in reference.pairs)
    return _digest([reference.reference_id, reference.video_id,
                    reference.tracking_session_id, pairs])


def _diagnosis(pair, source, policy, outcome, row, label, outgoing, incoming):
    a, b = source.get(pair.previous), source.get(pair.following)
    frame_gap = gap = distance = None
    overflow = False
    if a is None:
        reason = MissReason.MISSING_BOTH_SPANS if b is None else MissReason.MISSING_PREVIOUS_SPAN
    elif b is None:
        reason = MissReason.MISSING_FOLLOWING_SPAN
    else:
        frame_gap = b.first.frame_index - a.last.frame_index
        gap = b.first.timestamp - a.last.timestamp
        raw_distance = hypot(b.first.x - a.last.x, b.first.y - a.last.y)
        overflow = not isfinite(raw_distance)
        distance = None if overflow else raw_distance
        # The scan filters time first; the proposal primitive next checks
        # frame order and distance. These are operational gates, not causes
        # of upstream identity fragmentation or annotation mistakes.
        if gap <= 0:
            reason = MissReason.NON_POSITIVE_TIME_GAP
        elif gap > policy.max_gap_seconds:
            reason = MissReason.GAP_THRESHOLD
        elif frame_gap <= 0:
            reason = MissReason.NON_INCREASING_FRAME
        elif overflow or raw_distance > policy.max_distance_pixels:
            reason = MissReason.DISTANCE_THRESHOLD
        else:
            reason = MissReason.OUTPUT_CAP

    retained = row is not None
    return PairDiagnostic(
        pair, label, outcome, row.rank if retained else None,
        row.candidate_id if retained else None, a is not None, b is not None,
        frame_gap, gap, distance, overflow,
        reason if outcome is PairOutcome.FALSE_NEGATIVE else None,
        outgoing[pair.previous] - int(retained),
        incoming[pair.following] - int(retained),
    )


def analyze_candidate_errors(
    batch: CandidateBatch,
    reference: EvaluationReference,
    *,
    spans: tuple[TrackSpan, ...],
    scope: tuple[int, str],
    max_diagnostic_rows: int = MAX_DIAGNOSTIC_ROWS,
) -> ErrorAnalysisReport:
    """Classify the union of retained proposals and explicitly labelled pairs.

    Require original source metadata even for empty batches. Replay the
    generator with the supplied spans/policy and require exact batch equality
    before explaining misses. Missing source tracks are explicit outcomes,
    not assumed to be failed detections. No unlabelled pair is a negative.
    Replay equality and digests do not authenticate upstream provenance.
    """
    if not isinstance(reference, EvaluationReference):
        raise ValueError('Expected EvaluationReference')
    if not _scope_ok(scope) or scope != (reference.video_id, reference.tracking_session_id):
        raise ValueError('Source scope must match reference scope')
    if (type(max_diagnostic_rows) is not int
            or not 1 <= max_diagnostic_rows <= MAX_DIAGNOSTIC_ROWS):
        raise ValueError('Invalid diagnostic row budget')
    if not isinstance(spans, tuple):
        raise ValueError('Expected immutable source span tuple')
    _validate_batch(batch)
    if len(spans) > batch.policy.max_input_spans:
        raise ValueError('Input span limit exceeded')
    if len(reference.pairs) > max_diagnostic_rows or len(batch.candidates) > max_diagnostic_rows:
        raise ValueError('Diagnostic row budget exceeded; no partial report returned')

    source = {}
    for span in spans:
        if not isinstance(span, TrackSpan):
            raise ValueError('Expected TrackSpan')
        key = span.key
        if (key.video_id, key.tracking_session_id) != scope:
            raise ValueError('Out-of-scope source span')
        if key in source and source[key] != span:
            raise ValueError('Conflicting spans for one track')
        source[key] = span
    if any((row.proposal.previous.key.video_id, row.proposal.previous.key.tracking_session_id)
           != scope for row in batch.candidates):
        raise ValueError('Candidate batch scope does not match source')

    # Replay under the declared limits (including the output cap). A pair
    # that passes every gate but is absent can now be attributed to the cap.
    replay = generate_continuity_candidates(spans, batch.policy)
    if replay != batch:
        raise ValueError('Supplied source spans do not reproduce candidate batch')
    labels = {item.pair: item.label for item in reference.pairs}
    retained = {ContinuityPair(row.proposal.previous.key, row.proposal.following.key): row
                for row in batch.candidates}
    if len(labels.keys() | retained.keys()) > max_diagnostic_rows:
        raise ValueError('Diagnostic row budget exceeded; no partial report returned')

    outgoing = Counter(p.previous for p in retained)
    incoming = Counter(p.following for p in retained)
    rows = []
    retained_outcomes = {
        ReferenceLabel.POSITIVE: PairOutcome.TRUE_POSITIVE,
        ReferenceLabel.NEGATIVE: PairOutcome.FALSE_POSITIVE,
        ReferenceLabel.UNCERTAIN: PairOutcome.UNCERTAIN_RETAINED,
        None: PairOutcome.UNLABELLED_RETAINED,
    }
    absent_outcomes = {
        ReferenceLabel.POSITIVE: PairOutcome.FALSE_NEGATIVE,
        ReferenceLabel.NEGATIVE: PairOutcome.TRUE_NEGATIVE,
        ReferenceLabel.UNCERTAIN: PairOutcome.UNCERTAIN_NOT_RETAINED,
    }
    for pair, row in retained.items():
        label = labels.get(pair)
        rows.append(_diagnosis(pair, source, batch.policy, retained_outcomes[label],
                               row, label, outgoing, incoming))
    for pair in sorted(labels.keys() - retained.keys(),
                       key=lambda p: (p.previous.tracker_id, p.following.tracker_id)):
        label = labels[pair]
        rows.append(_diagnosis(pair, source, batch.policy, absent_outcomes[label],
                               None, label, outgoing, incoming))

    counts = evaluate_candidates(batch, reference)
    misses = Counter(row.miss_reason for row in rows if row.miss_reason is not None)
    # Invariant: all observed eligible misses must really have been capped.
    if (sum(misses.values()) != counts.false_negative
            or misses[MissReason.OUTPUT_CAP] > batch.omitted_candidate_count):
        raise ValueError('Inconsistent missed-positive diagnosis')
    return ErrorAnalysisReport(
        reference.reference_id, scope, _reference_digest(reference),
        _span_digest(scope, spans), batch.policy, batch.protocol,
        batch.input_count, batch.unique_track_count, batch.pair_checks,
        batch.eligible_count, len(batch.candidates), batch.omitted_candidate_count,
        counts, sum(r.outcome is PairOutcome.UNCERTAIN_NOT_RETAINED for r in rows),
        sum(r.outcome is PairOutcome.FALSE_POSITIVE and
            (r.alternative_successors > 0 or r.alternative_predecessors > 0) for r in rows),
        tuple(MissReasonCount(reason, misses[reason]) for reason in MissReason),
        tuple(rows),
    )
