"""Read-only ranking evaluation for retained local continuity proposals."""
from dataclasses import dataclass

from .candidate_batch import CandidateBatch
from .evaluation import ContinuityPair, EvaluationReference, ReferenceLabel
from .review import _validate_batch

RANKING_EVALUATION_PROTOCOL = 'ubaas-local-continuity-ranking-v1'


@dataclass(frozen=True)
class RankingAtK:
    """Global prefix of one review queue, not a per-query identity ranking."""
    k: int
    retrieved_count: int
    true_positive: int
    false_positive: int
    uncertain_predictions: int
    unlabelled_predictions: int
    missed_reference_positives: int
    judged_precision: float | None
    recall_at_k: float | None
    labelled_prediction_coverage: float | None
    precision_lower_bound: float | None
    precision_upper_bound: float | None

    @property
    def shortfall(self) -> int:
        return self.k - self.retrieved_count


@dataclass(frozen=True)
class CandidateRankingEvaluation:
    reference_id: str
    video_id: int
    tracking_session_id: str
    candidate_protocol: str
    retained_count: int
    eligible_count: int
    omitted_candidate_count: int
    reference_positive_count: int
    reference_negative_count: int
    reference_uncertain_count: int
    first_known_positive_rank: int | None
    at_k: tuple[RankingAtK, ...]
    protocol: str = RANKING_EVALUATION_PROTOCOL


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def evaluate_candidate_ranking(
    batch: CandidateBatch,
    reference: EvaluationReference,
    *,
    top_ks: tuple[int, ...] = (1, 5, 10),
    scope: tuple[int, str] | None = None,
) -> CandidateRankingEvaluation:
    """Evaluate original retained rank prefixes against independent labels.

    Cutoffs are distinct positive integers, in increasing order. A prefix
    contains min(k, retained_count) rows; unknowns occupy their original ranks.
    Judged precision excludes unknowns. Precision bounds use all retrieved rows
    (unknowns treated as wrong/correct respectively). Recall measures recovery
    of explicitly positive reference pairs, not all true identities.

    Empty batches carry no endpoint scope. In that case the caller must supply
    the original video/session scope from independent source metadata. This
    assertion cannot be authenticated here. Nonempty batches verify scope from
    the endpoints; any supplied scope must also match. No input is modified.
    """
    if not isinstance(reference, EvaluationReference):
        raise ValueError('Expected EvaluationReference')
    if (not isinstance(top_ks, tuple) or not 1 <= len(top_ks) <= 1000
            or any(type(k) is not int or k < 1 for k in top_ks)
            or any(a >= b for a, b in zip(top_ks, top_ks[1:]))):
        raise ValueError('Expected 1..1000 strictly increasing positive integer cutoffs')

    _validate_batch(batch)
    reference_scope = reference.video_id, reference.tracking_session_id
    if scope is not None and (
        not isinstance(scope, tuple) or len(scope) != 2
        or type(scope[0]) is not int or scope[0] < 1
        or not isinstance(scope[1], str) or not scope[1].strip()
        or scope != reference_scope
    ):
        raise ValueError('Explicit scope must match reference scope')
    if batch.candidates:
        key = batch.candidates[0].proposal.previous.key
        if (key.video_id, key.tracking_session_id) != reference_scope:
            raise ValueError('Candidate batch scope does not match reference')
    elif scope is None:
        raise ValueError('Explicit source scope required for an empty batch')

    labels = {item.pair: item.label for item in reference.pairs}
    positives = sum(label is ReferenceLabel.POSITIVE for label in labels.values())
    negatives = sum(label is ReferenceLabel.NEGATIVE for label in labels.values())
    uncertain = len(labels) - positives - negatives

    # Walk the original ranking once. Unknown candidates consume their positions.
    counts = {label: 0 for label in ReferenceLabel}
    counts[None] = 0
    retained = len(batch.candidates)
    cursor = 0
    first_positive = None

    def advance(stop: int) -> None:
        nonlocal cursor, first_positive
        while cursor < stop:
            row = batch.candidates[cursor]
            pair = ContinuityPair(row.proposal.previous.key, row.proposal.following.key)
            label = labels.get(pair)
            counts[label] += 1
            cursor += 1
            if label is ReferenceLabel.POSITIVE and first_positive is None:
                first_positive = row.rank

    results = []
    for k in top_ks:
        advance(min(k, retained))
        tp = counts[ReferenceLabel.POSITIVE]
        fp = counts[ReferenceLabel.NEGATIVE]
        unknown = counts[ReferenceLabel.UNCERTAIN] + counts[None]
        results.append(RankingAtK(
            k, cursor, tp, fp, counts[ReferenceLabel.UNCERTAIN], counts[None],
            positives - tp, _ratio(tp, tp + fp), _ratio(tp, positives),
            _ratio(tp + fp, cursor), _ratio(tp, cursor),
            _ratio(tp + unknown, cursor),
        ))
    # The first known positive describes the whole retained queue, independently
    # of requested cutoffs. Do not infer anything about omitted candidates.
    advance(retained)

    return CandidateRankingEvaluation(
        reference.reference_id, reference.video_id, reference.tracking_session_id,
        batch.protocol, retained, batch.eligible_count, batch.omitted_candidate_count,
        positives, negatives, uncertain, first_positive, tuple(results),
    )
