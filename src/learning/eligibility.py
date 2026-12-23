"""Fail-closed review-to-annotation matching; not a dataset export authorization."""
from dataclasses import dataclass
from src.behaviour.contracts import positive, interval, ids, digest
from src.annotation.domain import ValidationStatus
from .review_actions import ReviewAction

@dataclass(frozen=True, slots=True)
class AnnotationEvidence:
    """Trusted adapter must supply current approved annotation and resolved tracks."""
    event_id: int
    revision: int
    project_id: int
    video_id: int
    video_sha256: str
    track_ids: tuple[int, ...]
    category_id: int
    definition_version: int
    start: float
    end: float
    status: ValidationStatus
    validated: bool

    def __post_init__(self):
        for name in ('event_id','revision','project_id','video_id','category_id','definition_version'):
            positive(getattr(self,name),name)
        digest(self.video_sha256, 'Video hash')
        ids(self.track_ids, 'Tracks')
        interval(self.start,self.end)
        if not isinstance(self.status,ValidationStatus) or type(self.validated) is not bool:
            raise ValueError('Invalid validation evidence')

@dataclass(frozen=True, slots=True)
class EligibilityResult:
    item_id: str
    review_revision: int
    annotation: AnnotationEvidence | None
    reasons: tuple[str, ...]

    @property
    def eligible(self):
        return not self.reasons

    @property
    def eligible_for_training(self):
        # A match is not a persistent authorization or a dataset quality check.
        return False


def assess(queue, item_id, *, expected_revision, annotation=None):
    """Read current queue state atomically. Evidence freshness is adapter responsibility."""
    from .review_queue import ReviewQueue
    if not isinstance(queue, ReviewQueue):
        raise TypeError('Expected ReviewQueue')
    if type(expected_revision) is not int or expected_revision < 0:
        raise ValueError('Invalid revision')
    if annotation is not None and not isinstance(annotation, AnnotationEvidence):
        raise TypeError('Expected AnnotationEvidence')
    with queue._lock:
        item = queue._items[item_id]
        history = queue.history(item_id)
        revision = len(history)
        reasons = []
        if revision != expected_revision:
            reasons.append('stale_review')
        decision = history[-1] if history else None
        if decision is None or decision.action not in (ReviewAction.ACCEPT, ReviewAction.CHANGE):
            reasons.append('review_not_accepted')
        if annotation is None:
            reasons.append('missing_annotation')
        else:
            if annotation.status is not ValidationStatus.APPROVED or not annotation.validated:
                reasons.append('annotation_not_validated')
            p = item.record.data()['prediction']
            c = decision.correction if decision and decision.action is ReviewAction.CHANGE else None
            category = c.category_id if c else item.category_id
            label = next(l for l in p['model']['labels'] if l['category_id']==category)
            expected = (item.project_id,item.video_id,p['video_sha256'],tuple(p['track_ids']),category,label['definition_version'],c.start if c else item.start,c.end if c else item.end)
            actual = (annotation.project_id,annotation.video_id,annotation.video_sha256,annotation.track_ids,annotation.category_id,annotation.definition_version,annotation.start,annotation.end)
            for name,a,b in zip(('project','video','video_hash','tracks','category','definition','start','end'),actual,expected):
                if a != b:
                    reasons.append(name+'_mismatch')
        return EligibilityResult(item_id,revision,annotation,tuple(reasons))
