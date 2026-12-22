"""Bounded development/validation experiments for local continuity policies.

The input spans are fixed across trials. This module does not link identities,
learn appearance scores, modify tracks or persist/approve proposals.
"""
from dataclasses import dataclass, fields, replace
from hashlib import sha256
from math import isfinite
import json
import re

from .candidate_batch import CandidatePolicy, TrackSpan, generate_continuity_candidates
from .evaluation import EvaluationCounts, EvaluationReference, evaluate_candidates
from .evaluation_metrics import EvaluationMetrics, calculate_evaluation_metrics
from .ranking_evaluation import CandidateRankingEvaluation, evaluate_candidate_ranking
from .reference_dataset import ReferenceDataset

POLICY_EVALUATION_PROTOCOL = 'ubaas-local-continuity-policy-evaluation-v1'
MAX_POLICY_TRIALS = 100
MAX_CASES = 100
MAX_EVALUATIONS = 1000


def _valid_scope(scope):
    return (isinstance(scope, tuple) and len(scope) == 2
            and type(scope[0]) is int and scope[0] >= 1
            and isinstance(scope[1], str) and bool(scope[1].strip()))


@dataclass(frozen=True)
class PolicyEvaluationCase:
    """Independent source scope and explicitly labelled reference for one video.

    The caller declares the split and must ensure source completeness and
    annotation independence. Every labelled track must occur in the span set.
    """
    scope: tuple[int, str]
    split: str
    dataset: ReferenceDataset
    spans: tuple[TrackSpan, ...]

    def __post_init__(self):
        if not _valid_scope(self.scope):
            raise ValueError('Invalid source scope')
        if not isinstance(self.split, str) or self.split not in ('development', 'validation'):
            raise ValueError('Policy evaluation requires development or validation split')
        d = self.dataset
        if (not isinstance(d, ReferenceDataset) or not isinstance(d.reference, EvaluationReference)
                or not isinstance(d.annotation_source, str) or not d.annotation_source.strip()
                or not isinstance(d.version, str) or not d.version.strip()
                or not isinstance(d.sha256, str) or not re.fullmatch('[0-9a-f]{64}', d.sha256)):
            raise ValueError('Expected versioned reference dataset with SHA-256')
        if self.scope != (d.reference.video_id, d.reference.tracking_session_id):
            raise ValueError('Source scope does not match reference')
        if not isinstance(self.spans, tuple):
            raise ValueError('Expected immutable span tuple')
        unique = {}
        for span in self.spans:
            if not isinstance(span, TrackSpan):
                raise ValueError('Expected TrackSpan')
            key = span.key
            if (key.video_id, key.tracking_session_id) != self.scope:
                raise ValueError('Out-of-scope span')
            if key in unique and unique[key] != span:
                raise ValueError('Conflicting spans for one track')
            unique[key] = span
        for item in d.reference.pairs:
            if item.pair.previous not in unique or item.pair.following not in unique:
                raise ValueError('Reference track missing from source spans')


@dataclass(frozen=True)
class PolicyCaseMetadata:
    scope: tuple[int, str]
    reference_id: str
    annotation_source: str
    reference_version: str
    reference_sha256: str
    spans_sha256: str
    input_count: int


@dataclass(frozen=True)
class CasePolicyEvaluation:
    scope: tuple[int, str]
    input_count: int
    unique_track_count: int
    pair_checks: int
    counts: EvaluationCounts
    metrics: EvaluationMetrics
    ranking: CandidateRankingEvaluation


@dataclass(frozen=True)
class MacroMetric:
    """Equal weight per defined video; undefined cases are explicitly counted."""
    mean: float | None
    defined_cases: int


@dataclass(frozen=True)
class PolicyTrial:
    policy: CandidatePolicy
    cases: tuple[CasePolicyEvaluation, ...]
    pooled_counts: EvaluationCounts
    pooled_metrics: EvaluationMetrics
    macro_precision: MacroMetric
    macro_recall: MacroMetric
    macro_f1: MacroMetric
    macro_labelled_coverage: MacroMetric
    precision_lower_bound: float | None
    precision_upper_bound: float | None
    pair_checks: int
    eligible_count: int
    retained_count: int
    omitted_candidate_count: int


@dataclass(frozen=True)
class PolicyEvaluationReport:
    split: str
    cases: tuple[PolicyCaseMetadata, ...]
    top_ks: tuple[int, ...]
    max_total_pair_checks: int
    total_pair_checks: int
    trials: tuple[PolicyTrial, ...]
    protocol: str = POLICY_EVALUATION_PROTOCOL


def build_candidate_policy_grid(
    gap_seconds: tuple[float, ...],
    distance_pixels: tuple[float, ...],
    *,
    max_input_spans: int = 10000,
    max_pair_checks: int = 100000,
    max_candidates: int = 1000,
) -> tuple[CandidatePolicy, ...]:
    """Unique Cartesian grid in ascending gap/distance order, at most 100 trials."""
    if (not isinstance(gap_seconds, tuple) or not isinstance(distance_pixels, tuple)
            or not gap_seconds or not distance_pixels
            or len(gap_seconds) * len(distance_pixels) > MAX_POLICY_TRIALS):
        raise ValueError('Expected nonempty immutable grid of at most 100 policies')
    policies = tuple(CandidatePolicy(g, d, max_input_spans, max_pair_checks, max_candidates)
                     for g in gap_seconds for d in distance_pixels)
    return _validate_policies(policies)


def _validate_policies(policies):
    if (not isinstance(policies, tuple) or not 1 <= len(policies) <= MAX_POLICY_TRIALS
            or any(not isinstance(p, CandidatePolicy) for p in policies)):
        raise ValueError('Expected 1..100 candidate policies')
    if len(set(policies)) != len(policies):
        raise ValueError('Duplicate policy')
    budgets = {(p.max_input_spans, p.max_pair_checks, p.max_candidates) for p in policies}
    if len(budgets) != 1:
        raise ValueError('All policies must use identical input, pair and output budgets')
    return tuple(sorted(policies, key=lambda p: (p.max_gap_seconds, p.max_distance_pixels)))


def _metadata(case):
    def endpoint(e):
        # Integer ratios preserve source floating-point values exactly.
        return [e.key.tracker_id, e.frame_index, e.timestamp.as_integer_ratio(),
                e.x.as_integer_ratio(), e.y.as_integer_ratio()]
    payload = [case.scope, [[endpoint(s.first), endpoint(s.last)] for s in case.spans]]
    digest = sha256(json.dumps(payload, ensure_ascii=True, separators=(',', ':'),
                               allow_nan=False).encode('ascii')).hexdigest()
    d = case.dataset
    return PolicyCaseMetadata(case.scope, d.reference.reference_id, d.annotation_source,
                              d.version, d.sha256, digest, len(case.spans))


def _ratio(n, d):
    return n / d if d else None


def _macro(results, name):
    defined = [value for result in results
               if (value := getattr(result.metrics, name)) is not None]
    return MacroMetric(_ratio(sum(defined), len(defined)), len(defined))


def _pool(policy, results):
    counts = EvaluationCounts(*(sum(getattr(r.counts, f.name) for r in results)
                                for f in fields(EvaluationCounts)))
    metrics = calculate_evaluation_metrics(counts)
    unknown = counts.uncertain_predictions + counts.unlabelled_predictions
    return PolicyTrial(
        policy, results, counts, metrics,
        _macro(results, 'precision'), _macro(results, 'recall'),
        _macro(results, 'f1'), _macro(results, 'labelled_prediction_coverage'),
        _ratio(counts.true_positive, metrics.prediction_count),
        _ratio(counts.true_positive + unknown, metrics.prediction_count),
        sum(r.pair_checks for r in results),
        sum(r.ranking.eligible_count for r in results),
        sum(r.ranking.retained_count for r in results),
        sum(r.ranking.omitted_candidate_count for r in results),
    )


def evaluate_candidate_policies(
    cases: tuple[PolicyEvaluationCase, ...],
    policies: tuple[CandidatePolicy, ...],
    *,
    top_ks: tuple[int, ...] = (1, 5, 10),
    max_total_pair_checks: int = 1_000_000,
) -> PolicyEvaluationReport:
    """Regenerate and score each policy on exactly the same independent cases.

    One session per video avoids counting alternative runs of one video as
    independent cases. All cases must use one declared development/validation
    split. Thresholds are gap and pixel distance, not appearance probabilities.
    Budget failures raise; no partial trial/report is returned.
    """
    ordered = _validate_policies(policies)
    if (not isinstance(cases, tuple) or not 1 <= len(cases) <= MAX_CASES
            or any(not isinstance(c, PolicyEvaluationCase) for c in cases)):
        raise ValueError('Expected 1..100 policy evaluation cases')
    if len(cases) * len(ordered) > MAX_EVALUATIONS:
        raise ValueError('Policy/case evaluation limit exceeded')
    if len({c.split for c in cases}) != 1:
        raise ValueError('Do not mix development and validation splits')
    if len({c.scope[0] for c in cases}) != len(cases):
        raise ValueError('Use one source session per video per experiment')
    if type(max_total_pair_checks) is not int or max_total_pair_checks < 1:
        raise ValueError('Expected positive total pair-check budget')
    # Apply the same cutoff contract as the ranking evaluator before generation.
    if (not isinstance(top_ks, tuple) or not 1 <= len(top_ks) <= 1000
            or any(type(k) is not int or k < 1 for k in top_ks)
            or any(a >= b for a, b in zip(top_ks, top_ks[1:]))):
        raise ValueError('Expected strictly increasing positive integer cutoffs')
    if len(cases) * len(ordered) * len(top_ks) > 100_000:
        raise ValueError('Ranking summary limit exceeded')
    cases = tuple(sorted(cases, key=lambda c: c.scope[0]))
    if any(len(c.spans) > ordered[0].max_input_spans for c in cases):
        raise ValueError('Input span limit exceeded')
    metadata = tuple(_metadata(c) for c in cases)

    total_checks = 0
    trials = []
    for policy in ordered:
        results = []
        for case in cases:
            # Bound actual scoring work before generation, not after it.
            # With no remaining budget a further run cannot be certified by
            # this generator (which requires a positive limit).
            remaining = max_total_pair_checks - total_checks
            if remaining <= 0:
                raise ValueError('Total pair-check budget exhausted; no partial report returned')
            effective = replace(policy, max_pair_checks=min(policy.max_pair_checks, remaining))
            try:
                batch = generate_continuity_candidates(case.spans, effective)
            except ValueError as exc:
                if (effective.max_pair_checks < policy.max_pair_checks
                        and str(exc).startswith('Candidate pair budget exceeded')):
                    raise ValueError('Total pair-check budget exceeded; no partial report returned') from exc
                raise
            # A completed scan under a tighter budget is identical to a
            # completed scan under the declared policy. No cap was changed.
            total_checks += batch.pair_checks
            reference = case.dataset.reference
            ranking = evaluate_candidate_ranking(batch, reference, top_ks=top_ks,
                                                 scope=case.scope)
            counts = evaluate_candidates(batch, reference)
            results.append(CasePolicyEvaluation(
                case.scope, batch.input_count, batch.unique_track_count,
                batch.pair_checks, counts, calculate_evaluation_metrics(counts), ranking,
            ))
        trials.append(_pool(policy, tuple(results)))
    return PolicyEvaluationReport(cases[0].split, metadata, top_ks,
                                  max_total_pair_checks, total_checks, tuple(trials))


def select_candidate_policy(
    report: PolicyEvaluationReport,
    *,
    min_recall: float,
    min_precision_lower_bound: float,
    min_labelled_coverage: float,
) -> PolicyTrial | None:
    """Optional decision aid using explicit pooled constraints, never auto-apply.

    Undefined metrics fail the constraints, even if their minimum is zero.
    Minimize retained queue burden; ties prefer higher known-positive recall,
    then higher conservative precision, then ascending gap/distance. Pooled
    thresholds can hide weak videos: inspect per-case outputs before choosing.
    """
    if (not isinstance(report, PolicyEvaluationReport)
            or report.protocol != POLICY_EVALUATION_PROTOCOL
            or report.split not in ('development', 'validation')):
        raise ValueError('Expected development/validation policy evaluation report')
    limits = (min_recall, min_precision_lower_bound, min_labelled_coverage)
    for value in limits:
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or not 0 <= value <= 1 or not isfinite(value)):
            raise ValueError('Selection minima must be finite numbers in [0, 1]')
    feasible = []
    for trial in report.trials:
        values = (trial.pooled_metrics.recall, trial.precision_lower_bound,
                  trial.pooled_metrics.labelled_prediction_coverage)
        if all(v is not None and v >= minimum for v, minimum in zip(values, limits)):
            feasible.append(trial)
    return min(feasible, key=lambda t: (
        t.retained_count, -t.pooled_metrics.recall, -t.precision_lower_bound,
        t.policy.max_gap_seconds, t.policy.max_distance_pixels,
    ), default=None)
