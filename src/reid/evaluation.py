"""Read-only evaluation contracts for local track continuity proposals."""
from dataclasses import dataclass
from enum import Enum
from .gallery import TrackKey
from .candidate_batch import CandidateBatch, CONTINUITY_CANDIDATE_PROTOCOL


class ReferenceLabel(str, Enum):
    POSITIVE = 'positive'
    NEGATIVE = 'negative'
    UNCERTAIN = 'uncertain'


@dataclass(frozen=True)
class ContinuityPair:
    previous: TrackKey
    following: TrackKey

    def __post_init__(self):
        a, b = self.previous, self.following
        if not isinstance(a, TrackKey) or not isinstance(b, TrackKey):
            raise ValueError('Expected track keys')
        if a == b or (a.video_id, a.tracking_session_id) != (b.video_id, b.tracking_session_id):
            raise ValueError('Expected distinct tracks within one session')


@dataclass(frozen=True)
class ReferencePair:
    pair: ContinuityPair
    label: ReferenceLabel

    def __post_init__(self):
        if not isinstance(self.pair, ContinuityPair) or not isinstance(self.label, ReferenceLabel):
            raise ValueError('Invalid reference pair')


@dataclass(frozen=True)
class EvaluationReference:
    reference_id: str
    video_id: int
    tracking_session_id: str
    pairs: tuple[ReferencePair, ...]

    def __post_init__(self):
        if not isinstance(self.reference_id, str) or not self.reference_id.strip():
            raise ValueError('Reference ID required')
        if type(self.video_id) is not int or self.video_id < 1 or not isinstance(self.tracking_session_id, str) or not self.tracking_session_id.strip():
            raise ValueError('Invalid reference scope')
        if not isinstance(self.pairs, tuple):
            raise ValueError('Expected immutable reference tuple')
        seen = set()
        for item in self.pairs:
            if not isinstance(item, ReferencePair):
                raise ValueError('Invalid reference item')
            key = item.pair.previous
            if (key.video_id, key.tracking_session_id) != (self.video_id, self.tracking_session_id) or item.pair in seen:
                raise ValueError('Out-of-scope or duplicate reference pair')
            seen.add(item.pair)


@dataclass(frozen=True)
class EvaluationCounts:
    true_positive: int
    false_positive: int
    false_negative: int
    true_negative: int
    uncertain_predictions: int
    unlabelled_predictions: int


def evaluate_candidates(batch: CandidateBatch, reference: EvaluationReference) -> EvaluationCounts:
    """Compare retained proposals with explicit reference labels only.

    Missing labels are not negatives. Omitted proposals count as absent, so
    results measure the retained queue, not the uncapped generator.
    """
    if not isinstance(batch, CandidateBatch) or not isinstance(reference, EvaluationReference):
        raise ValueError('Expected batch and reference')
    if batch.protocol != CONTINUITY_CANDIDATE_PROTOCOL:
        raise ValueError('Unsupported candidate protocol')
    predicted = set()
    for item in batch.candidates:
        pair = ContinuityPair(item.proposal.previous.key, item.proposal.following.key)
        key = pair.previous
        if (key.video_id, key.tracking_session_id) != (reference.video_id, reference.tracking_session_id) or pair in predicted:
            raise ValueError('Out-of-scope or duplicate prediction')
        predicted.add(pair)
    labels = {item.pair: item.label for item in reference.pairs}
    positive = {p for p, label in labels.items() if label is ReferenceLabel.POSITIVE}
    negative = {p for p, label in labels.items() if label is ReferenceLabel.NEGATIVE}
    uncertain = {p for p, label in labels.items() if label is ReferenceLabel.UNCERTAIN}
    return EvaluationCounts(len(predicted & positive), len(predicted & negative),
                            len(positive - predicted), len(negative - predicted),
                            len(predicted & uncertain), len(predicted - labels.keys()))
