"""Cross-service acceptance against PostgreSQL; fixture rolls back all writes."""
from dataclasses import replace
import pytest
from sqlalchemy import text
from src.annotation import (SelectionContext, ManualEventRequest, EventKind, BatchDraft,
    EventEditTarget, TimelineEdit, TimelineOperation, MetadataEdit, NotesPatch,
    ConfidencePatch, FieldOperation, ValidationStatus)
from src.services import ManualEventService, BatchAnnotationService, TimelineService, EventMetadataService
from src.services.manual_review_service import ManualReviewService, ReviewRequest, ReviewDecision
from src.services.manual_history_service import ManualHistoryService
from src.services.behaviour_revision_service import StaleBehaviourRevision
from src.services.exceptions import InvalidAnnotationError
from test_behaviour_annotation_integration import lab, META, scope, assert_chain


def target(lab, e):
    return EventEditTarget(*scope(lab,e), e.revision)


def request(lab, category, start=2, end=8):
    svc=ManualEventService(lab.s)
    ctx=SelectionContext(lab.p.id,lab.v.id,start)
    token=svc.selection.catalog(ctx).select_track(lab.track.id)
    choice=next(c for c in svc.categories(ctx) if c.category_id==category.id)
    return ManualEventRequest(token,choice,EventKind.DURATION,start,end,**META)


def decide(lab,e,decision):
    return ManualReviewService(lab.s).decide(ReviewRequest(target(lab,e),decision,**META,confirmed=True))


def test_full_manual_workflow(lab):
    batch=BatchDraft(lab.p.id,lab.v.id,(request(lab,lab.walk),request(lab,lab.phone)))
    walk,phone=BatchAnnotationService(lab.s).save(batch)
    review=ManualReviewService(lab.s)
    assert {x.target.event_id for x in review.queue(lab.p.id,lab.v.id)}=={walk.event_id,phone.event_id}
    walk=decide(lab,walk,ReviewDecision.APPROVE)
    assert lab.rev.is_training_eligible(*scope(lab,walk))
    moved=TimelineService(lab.s).apply(TimelineEdit(target(lab,walk),TimelineOperation.MOVE,4,**META))
    assert moved.after['start_time']==4 and moved.after['end_time']==10
    edited=EventMetadataService(lab.s).save(MetadataEdit(target(lab,moved),**META,
        notes=NotesPatch(FieldOperation.SET,'Observed again'),confidence=ConfidencePatch(FieldOperation.SET,0)))
    history=ManualHistoryService(lab.s)
    undone=history.undo(target(lab,edited),**META,confirmed=True)
    assert undone.after['notes']==moved.after['notes']
    redone=history.redo(target(lab,undone),**META,confirmed=True)
    assert redone.after['notes']=='Observed again' and redone.after['confidence']==0
    assert not lab.rev.is_training_eligible(*scope(lab,redone))
    final=decide(lab,redone,ReviewDecision.APPROVE)
    assert lab.rev.is_training_eligible(*scope(lab,final))
    assert_chain(lab,final,['submit','approve','correct','correct','restore','restore','approve'])
    assert lab.rev.current(*scope(lab,phone)).revision==1


def test_reopen_and_stale_review(lab):
    e=ManualEventService(lab.s).save(request(lab,lab.walk))
    approved=decide(lab,e,ReviewDecision.APPROVE)
    reopened=decide(lab,approved,ReviewDecision.REOPEN)
    assert reopened.after['validation_status']=='pending'
    assert not lab.rev.is_training_eligible(*scope(lab,reopened))
    with pytest.raises(StaleBehaviourRevision):decide(lab,approved,ReviewDecision.REJECT)
    with pytest.raises(InvalidAnnotationError):ManualHistoryService(lab.s).undo(target(lab,reopened),**META,confirmed=True)
    rejected=decide(lab,reopened,ReviewDecision.REJECT)
    assert_chain(lab,rejected,['submit','approve','correct','reject'])


def test_exclusive_conflict_through_review(lab):
    svc=ManualEventService(lab.s)
    a=svc.save(request(lab,lab.walk)); b=svc.save(request(lab,lab.run))
    decide(lab,a,ReviewDecision.APPROVE)
    assert not ManualReviewService(lab.s).inspect(target(lab,b)).can_approve
    with pytest.raises(InvalidAnnotationError):decide(lab,b,ReviewDecision.APPROVE)
    assert lab.rev.current(*scope(lab,b)).revision==1
    assert not lab.rev.is_training_eligible(*scope(lab,b))


def test_outer_rollback(lab):
    with pytest.raises(RuntimeError,match='rollback'):
        with lab.s.begin_nested():
            e=ManualEventService(lab.s).save(request(lab,lab.walk))
            decide(lab,e,ReviewDecision.APPROVE)
            raise RuntimeError('rollback')
    assert not ManualReviewService(lab.s).queue(lab.p.id,lab.v.id,status=None)
    lab.s.execute(text('SET CONSTRAINTS ALL IMMEDIATE'))
