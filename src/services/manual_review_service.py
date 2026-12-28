"""Researcher review queue; caller owns transaction and commit."""
from dataclasses import dataclass
from enum import Enum
from src.annotation import EventEditTarget, ValidationStatus, ConfidenceFilter, filter_confidence
from src.services.event_metadata_service import EventMetadataService
from src.services.behaviour_revision_service import BehaviourRevisionService, StaleBehaviourRevision, _metadata
from src.services.exceptions import InvalidAnnotationError

class ReviewDecision(str, Enum):
    APPROVE = 'approved'
    REJECT = 'rejected'
    REOPEN = 'pending'

@dataclass(frozen=True, slots=True)
class ReviewRequest:
    target: EventEditTarget
    decision: ReviewDecision
    actor: str
    reason: str
    confirmed: bool = False

    def __post_init__(self):
        if not isinstance(self.target, EventEditTarget) or not isinstance(self.decision, ReviewDecision):
            raise InvalidAnnotationError('Invalid review request')
        _metadata(self.actor, self.reason)
        if self.confirmed is not True:
            raise InvalidAnnotationError('Explicit researcher confirmation required')

class ManualReviewService:
    def __init__(self, session):
        self.session = session
        self.revisions = BehaviourRevisionService(session)
        self.metadata = EventMetadataService(session)

    def queue(self, project_id, video_id, *, status=ValidationStatus.PENDING,
              mode=ConfidenceFilter.ALL, threshold=.5):
        if status is not None and not isinstance(status, ValidationStatus):
            raise InvalidAnnotationError('Invalid status filter')
        events = self.metadata.list(project_id, video_id, mode=mode, threshold=threshold)
        return tuple(e for e in events if status is None or e.status is status)

    def inspect(self, target):
        entry = self.revisions.current(target.project_id, target.video_id, target.event_id)
        if entry.revision != target.expected_revision:
            raise StaleBehaviourRevision('Reload before review')
        return self.revisions.validate(target.project_id, target.video_id, target.event_id)

    def decide(self, request):
        if not isinstance(request, ReviewRequest):
            raise InvalidAnnotationError('Expected review request')
        t = request.target
        if request.decision is not ReviewDecision.REOPEN:
            return self.revisions.review(t.project_id, t.video_id, t.event_id,
                expected_revision=t.expected_revision, decision=request.decision.value,
                actor=request.actor, reason=request.reason)
        actor, reason = _metadata(request.actor, request.reason)
        with self.session.begin_nested():
            self.revisions._serialize(t.video_id)
            event = self.revisions._lock(t.project_id, t.video_id, t.event_id, t.expected_revision)
            if event.validation_status not in ('approved', 'rejected'):
                raise InvalidAnnotationError('Only reviewed events can be reopened')
            before = self.revisions._state(event.id)
            with self.revisions._authorized(event.id):
                event.validation_status = 'pending'
                # Existing journal contract: status-only correction, no definition refresh.
                return self.revisions._record(event, 'correct', actor, reason, before)

    def decide_many(self,requests):
        """One video, distinct targets, explicit individual revisions; all or none."""
        requests=tuple(requests)
        if not requests or len(requests)>100 or not all(isinstance(r,ReviewRequest) for r in requests):
            raise InvalidAnnotationError("Select 1–100 explicit review requests")
        first=requests[0]
        if len({r.target.event_id for r in requests})!=len(requests) or any(
            (r.target.project_id,r.target.video_id,r.actor)!=(first.target.project_id,first.target.video_id,first.actor) for r in requests):
            raise InvalidAnnotationError("Batch requires one scope/researcher and distinct events")
        with self.session.begin_nested():
            self.revisions._serialize(first.target.video_id)
            for r in requests:self.inspect(r.target)
            # Each approve rechecks against previous approvals in this same transaction.
            return tuple(self.decide(r) for r in sorted(requests,key=lambda r:r.target.event_id))
