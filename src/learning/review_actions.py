"""Researcher decisions, separate from immutable model evidence and training labels."""
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from src.behaviour.contracts import interval, positive, string

class ReviewAction(str, Enum):
    ACCEPT = 'accept'
    REJECT = 'reject'
    CHANGE = 'change'
    UNCERTAIN = 'uncertain'
    SKIP = 'skip'
    REOPEN = 'reopen'

@dataclass(frozen=True, slots=True)
class Correction:
    category_id: int
    start: float
    end: float
    definition_version: int
    def __post_init__(self):
        positive(self.category_id, 'Category ID')
        positive(self.definition_version, 'Definition version')
        interval(self.start, self.end)

@dataclass(frozen=True, slots=True)
class ReviewDecision:
    item_id: str
    revision: int
    action: ReviewAction
    reviewer: str
    reason: str
    created_at: datetime
    correction: Correction | None = None
    @property
    def eligible_for_training(self):
        return False

class ReviewConflict(ValueError):
    """Stale revision or invalid transition."""

def validate_text(value, name, maximum):
    string(value, name)
    if len(value) > maximum:
        raise ValueError(f'{name} too long')
