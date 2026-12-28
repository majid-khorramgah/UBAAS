"""Session-local, revision-bound interval drafts. No database or Qt dependency."""
from dataclasses import dataclass, replace
from .domain import BehaviourDomainError, _number
from .timeline import TimelineEdit, TimelineEvent, TimelineOperation
from .live_timeline import LiveInterval, live_interval


@dataclass(frozen=True, slots=True)
class FinalIntervalEdit(TimelineEdit):
    """Absolute final interval, not a series of intermediate database mutations."""
    final_start: float = 0.0
    final_end: float = 0.0

    def __post_init__(self):
        TimelineEdit.__post_init__(self)
        _number(self.final_start, "Final start")
        _number(self.final_end, "Final end")
        if not 0 <= self.final_start <= self.final_end:
            raise BehaviourDomainError("Invalid final interval")


def validate_final(event, start, end, duration, bounds=None):
    """Retain event kind, check exact final endpoints without clipping."""
    for name, value in (("Start", start), ("End", end), ("Duration", duration)):
        _number(value, name)
    lower, upper = bounds if bounds is not None else (0, duration)
    if not max(0, lower) <= start <= end <= min(duration, upper):
        raise BehaviourDomainError(f"Attempted {start:g}–{end:g}s; permitted {max(0, lower):g}–{min(duration, upper):g}s")
    if (event.start == event.end) != (start == end):
        raise BehaviourDomainError("Final interval must retain its event kind")
    if (start, end) == (event.start, event.end):
        raise BehaviourDomainError("No timeline change")
    return start, end


@dataclass(frozen=True, slots=True)
class IntervalDraft:
    original: TimelineEvent
    start: float
    end: float

    @property
    def effective(self):
        return replace(self.original, start=self.start, end=self.end)

    @property
    def display(self):
        return LiveInterval(self.start, self.end, self.start, self.start, True,
                            f"Draft {self.start:g}–{self.end:g}s · duration {self.end-self.start:g}s")


class DraftLedger:
    """Each action is undoable, and edits remain independent across event IDs.
    The original optimistic revision never changes on refresh or selection.
    """
    def __init__(self):
        self.items = {}
        self._undo = []
        self._redo = []

    def effective(self, event):
        item = self.items.get(event.target.event_id)
        if item is not None and item.original == event:
            return item.effective
        return event

    def stage(self, event, start, end, duration, bounds=None):
        eid = event.target.event_id
        prior = self.items.get(eid)
        if prior is not None and prior.original != event:
            raise BehaviourDomainError("Draft is stale; discard before editing the changed event")
        if (start, end) == (event.start, event.end):
            after = None
        else:
            validate_final(event, start, end, duration, bounds)
            after = IntervalDraft(event, start, end)
        if after == prior:
            return
        self._change(eid, after)
        self._undo.append((eid, prior, after))
        self._redo.clear()

    def gesture(self, event, operation, target, duration, **options):
        result = live_interval(self.effective(event), operation, target, duration, **options)
        if not result.valid:
            raise BehaviourDomainError(result.message)
        self.stage(event, result.start, result.end, duration, options.get("bounds"))
        return result

    def _change(self, eid, value):
        if value is None:
            self.items.pop(eid, None)
        else:
            self.items[eid] = value

    def discard(self, eid):
        prior = self.items.get(eid)
        if prior is not None:
            self._change(eid, None)
            self._undo.append((eid, prior, None))
            self._redo.clear()

    def clear(self):
        self.items.clear()
        self._undo.clear()
        self._redo.clear()

    def undo(self):
        if not self._undo:
            return False
        eid, before, after = self._undo.pop()
        self._change(eid, before)
        self._redo.append((eid, before, after))
        return True

    def redo(self):
        if not self._redo:
            return False
        eid, before, after = self._redo.pop()
        self._change(eid, after)
        self._undo.append((eid, before, after))
        return True

    def committed(self, ids):
        ids = set(ids)
        for eid in ids:
            self.items.pop(eid, None)
        # Committed revisions cannot be resurrected by local draft undo.
        self._undo = [x for x in self._undo if x[0] not in ids]
        self._redo = [x for x in self._redo if x[0] not in ids]

    def requests(self, snapshot, ids, actor, reason, policy, evidence, coverage, locked=()):
        result = []
        ids = tuple(dict.fromkeys(ids))
        if not ids or len(ids) > 100:
            raise BehaviourDomainError("Apply 1–100 drafted events at a time")
        for eid in ids:
            if eid in locked:
                raise BehaviourDomainError(f"Event #{eid} is locked")
            item = self.items[eid]
            event = snapshot.event(eid)
            if item.original != event:
                raise BehaviourDomainError(f"Event #{eid} changed in database; discard stale draft")
            if event.operational and not evidence:
                raise BehaviourDomainError(f"Reconfirm operational evidence for event #{eid}")
            validate_final(event, item.start, item.end, snapshot.duration, coverage.get(event.track_id))
            result.append(FinalIntervalEdit(event.target, TimelineOperation.MOVE, item.start,
                          actor, reason, policy, evidence, item.start, item.end))
        return tuple(result)
