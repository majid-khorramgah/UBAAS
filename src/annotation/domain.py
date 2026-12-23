"""Storage-independent contracts for observable behavioural annotations."""
from dataclasses import dataclass
from enum import Enum
from math import isfinite
from typing import Protocol


class BehaviourDomainError(ValueError):
    """Invalid domain input."""


class EventKind(str, Enum):
    INSTANTANEOUS = 'instantaneous'
    DURATION = 'duration'


class ValidationStatus(str, Enum):
    PENDING = 'pending'
    APPROVED = 'approved'
    REJECTED = 'rejected'


def _id(value, name, optional=False):
    if optional and value is None:
        return
    if type(value) is not int or value <= 0:
        raise BehaviourDomainError(f'{name} must be a positive integer')


def _number(value, name):
    if type(value) not in (int, float):
        raise BehaviourDomainError(f'{name} must be finite numeric')
    try:
        valid = isfinite(value)
    except OverflowError:
        valid = False
    if not valid:
        raise BehaviourDomainError(f'{name} must be finite numeric')


@dataclass(frozen=True, slots=True)
class BehaviourEventDraft:
    project_id: int
    video_id: int
    behaviour_category_id: int
    start_time: float
    end_time: float
    subject_id: int | None = None
    track_id: int | None = None
    segment_id: int | None = None
    confidence: float | None = None
    notes: str | None = None

    def __post_init__(self):
        for name in ('project_id', 'video_id', 'behaviour_category_id'):
            _id(getattr(self, name), name)
        for name in ('subject_id', 'track_id', 'segment_id'):
            _id(getattr(self, name), name, True)
        _number(self.start_time, 'start_time')
        _number(self.end_time, 'end_time')
        if not 0 <= self.start_time <= self.end_time:
            raise BehaviourDomainError('Invalid event interval')
        if self.confidence is not None:
            _number(self.confidence, 'confidence')
            if not 0 <= self.confidence <= 1:
                raise BehaviourDomainError('Confidence outside [0, 1]')
        if self.notes is not None and not isinstance(self.notes, str):
            raise BehaviourDomainError('Notes must be text')

    @property
    def kind(self) -> EventKind:
        return EventKind.INSTANTANEOUS if self.start_time == self.end_time else EventKind.DURATION

    @classmethod
    def instantaneous(cls, project_id, video_id, behaviour_category_id, timestamp, **fields):
        return cls(project_id, video_id, behaviour_category_id, timestamp, timestamp, **fields)

    @classmethod
    def interval(cls, project_id, video_id, behaviour_category_id, start_time, end_time, **fields):
        draft = cls(project_id, video_id, behaviour_category_id, start_time, end_time, **fields)
        if draft.kind is not EventKind.DURATION:
            raise BehaviourDomainError('Duration event requires positive duration')
        return draft

    @property
    def duration(self) -> float:
        return self.end_time - self.start_time


@dataclass(frozen=True, slots=True)
class BehaviourEventSnapshot:
    event_id: int
    draft: BehaviourEventDraft
    status: ValidationStatus

    def __post_init__(self):
        _id(self.event_id, 'event_id')
        if not isinstance(self.draft, BehaviourEventDraft):
            raise BehaviourDomainError('Invalid draft')
        if not isinstance(self.status, ValidationStatus):
            raise BehaviourDomainError('Invalid status')

    @property
    def eligible_for_training(self) -> bool:
        """Approval gate only; dataset quality checks remain necessary."""
        return self.status is ValidationStatus.APPROVED


class BehaviourWriter(Protocol):
    def submit(self, draft: BehaviourEventDraft) -> BehaviourEventSnapshot: ...
