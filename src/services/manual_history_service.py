"""Explicit historical undo/redo; append-only, never restores approval."""
from dataclasses import dataclass
from src.annotation import EventEditTarget
from src.services.behaviour_revision_service import BehaviourRevisionService, StaleBehaviourRevision, _metadata
from src.services.exceptions import InvalidAnnotationError


def compare_states(before, after):
    """Detached field differences, including missing versus null."""
    return {k: (before.get(k), after.get(k)) for k in sorted(before.keys() | after.keys())
            if k not in before or k not in after or before[k] != after[k]}


@dataclass(frozen=True, slots=True)
class HistoryRequest:
    target: EventEditTarget
    source_revision: int
    actor: str
    reason: str
    confirmed: bool = False

    def __post_init__(self):
        if not isinstance(self.target, EventEditTarget) or type(self.source_revision) is not int or not 0 < self.source_revision < self.target.expected_revision:
            raise InvalidAnnotationError('Select an earlier recorded revision')
        _metadata(self.actor, self.reason)
        if self.confirmed is not True:
            raise InvalidAnnotationError('Explicit researcher confirmation required')


class ManualHistoryService:
    def __init__(self, session):
        self.revisions = BehaviourRevisionService(session)

    def history(self, target):
        if not isinstance(target, EventEditTarget):
            raise InvalidAnnotationError('Expected event target')
        rows = self.revisions.history(target.project_id, target.video_id, target.event_id)
        if not rows or rows[-1].revision != target.expected_revision:
            raise StaleBehaviourRevision('Reload history before continuing')
        return rows

    def preview(self, request):
        if not isinstance(request, HistoryRequest):
            raise InvalidAnnotationError('Expected history request')
        rows = self.history(request.target)
        source = next((r for r in rows if r.revision == request.source_revision), None)
        if source is None:
            raise InvalidAnnotationError('Revision not found')
        return compare_states(rows[-1].after, source.after)

    def restore(self, request):
        if not isinstance(request, HistoryRequest):
            raise InvalidAnnotationError('Expected history request')
        t = request.target
        return self.revisions.restore(t.project_id, t.video_id, t.event_id, request.source_revision,
            expected_revision=t.expected_revision, actor=request.actor, reason=request.reason)

    def undo(self, target, *, actor, reason, confirmed=False):
        # Undo the latest recorded content change, not an approval decision.
        rows = self.history(target)
        latest = rows[-1]
        if latest.action != 'correct' or len(rows) < 2:
            raise InvalidAnnotationError('Undo requires a latest correction; use explicit historical recovery otherwise')
        prior = rows[-2]
        if not (compare_states(prior.after, latest.after).keys() - {'revision','validation_status'}):
            raise InvalidAnnotationError('No content change to undo')
        return self.restore(HistoryRequest(target, prior.revision, actor, reason, confirmed))

    def redo(self, target, *, actor, reason, confirmed=False):
        rows = self.history(target)
        latest = rows[-1]
        # Only immediate reversal of a restore; intervening decisions invalidate redo.
        if latest.action != 'restore' or len(rows) < 2:
            raise InvalidAnnotationError('Redo requires an immediately preceding recovery')
        return self.restore(HistoryRequest(target, rows[-2].revision, actor, reason, confirmed))
