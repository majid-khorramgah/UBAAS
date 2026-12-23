"""One observable event shared by distinct research subjects.

Membership is explicit, never inferred from tracker identifiers or Re-ID scores.
"""
from dataclasses import dataclass

from .operational import OperationalEvidence
from .domain import BehaviourDomainError, BehaviourEventDraft, BehaviourEventSnapshot, _id


def _participants(participant_ids: tuple[int, ...] | list[int]) -> tuple[int, ...]:
    if not isinstance(participant_ids, (tuple, list)):
        raise BehaviourDomainError("Participant IDs must be a tuple or list")
    if len(participant_ids) < 2:
        raise BehaviourDomainError("A multi-subject event needs at least two participants")
    for subject_id in participant_ids:
        _id(subject_id, "participant subject ID")
        if subject_id > 2**31 - 1:
            raise BehaviourDomainError("Participant subject ID exceeds database range")
    if len(set(participant_ids)) != len(participant_ids):
        raise BehaviourDomainError("Duplicate participant subject IDs")
    return tuple(sorted(participant_ids))


@dataclass(frozen=True, slots=True)
class MultiSubjectEventDraft:
    """Shared timing/category with an unordered, canonical subject membership."""

    event: BehaviourEventDraft
    participant_ids: tuple[int, ...]
    operational_evidence: OperationalEvidence | None = None

    def __post_init__(self):
        if not isinstance(self.event, BehaviourEventDraft):
            raise BehaviourDomainError("Expected BehaviourEventDraft")
        if self.event.subject_id is not None or self.event.track_id is not None:
            raise BehaviourDomainError("Shared event cannot have a primary subject or track")
        object.__setattr__(self, "participant_ids", _participants(self.participant_ids))
        if self.operational_evidence is not None and not isinstance(self.operational_evidence, OperationalEvidence):
            raise BehaviourDomainError("Expected OperationalEvidence")


@dataclass(frozen=True, slots=True)
class MultiSubjectEventSnapshot:
    """Detached event plus membership. Approval applies to the whole event."""

    event: BehaviourEventSnapshot
    participant_ids: tuple[int, ...]
    operational_evidence: OperationalEvidence | None = None

    def __post_init__(self):
        if not isinstance(self.event, BehaviourEventSnapshot):
            raise BehaviourDomainError("Expected BehaviourEventSnapshot")
        validated = MultiSubjectEventDraft(self.event.draft, self.participant_ids, self.operational_evidence)
        object.__setattr__(self, "participant_ids", validated.participant_ids)

    @property
    def event_id(self) -> int:
        return self.event.event_id

    @property
    def eligible_for_training(self) -> bool:
        return self.event.eligible_for_training
