"""Temporal semantics in video seconds; intervals are half-open [start, end)."""
from .domain import BehaviourEventDraft, BehaviourDomainError, EventKind, _number


def active_at(event: BehaviourEventDraft, timestamp: float) -> bool:
    _number(timestamp, 'timestamp')
    if timestamp < 0:
        raise BehaviourDomainError('Negative timestamp')
    if event.kind is EventKind.INSTANTANEOUS:
        return timestamp == event.start_time
    return event.start_time <= timestamp < event.end_time


def overlaps(a: BehaviourEventDraft, b: BehaviourEventDraft) -> bool:
    if (a.project_id, a.video_id) != (b.project_id, b.video_id):
        return False
    if a.kind is EventKind.INSTANTANEOUS:
        return active_at(b, a.start_time)
    if b.kind is EventKind.INSTANTANEOUS:
        return active_at(a, b.start_time)
    return max(a.start_time, b.start_time) < min(a.end_time, b.end_time)
