from unittest.mock import Mock
import pytest
from src.annotation import EventEditTarget, ValidationStatus
from src.services.manual_review_service import ManualReviewService, ReviewDecision, ReviewRequest
from src.services.exceptions import InvalidAnnotationError
from src.services.behaviour_revision_service import StaleBehaviourRevision

T=EventEditTarget(1,2,3,4)
@pytest.mark.parametrize('confirmed',[False,None,1,'yes'])
def test_confirmation(confirmed):
    with pytest.raises(InvalidAnnotationError): ReviewRequest(T,ReviewDecision.APPROVE,'R','Observed',confirmed)

@pytest.mark.parametrize('actor,reason',[('', 'x'),('R',''),('R','\x00')])
def test_metadata(actor,reason):
    with pytest.raises(InvalidAnnotationError): ReviewRequest(T,ReviewDecision.APPROVE,actor,reason,True)

@pytest.mark.parametrize('decision',[ReviewDecision.APPROVE,ReviewDecision.REJECT])
def test_review_delegates(decision):
    svc=ManualReviewService(Mock());svc.revisions=Mock()
    result=svc.decide(ReviewRequest(T,decision,'R','Observed',True))
    svc.revisions.review.assert_called_once_with(1,2,3,expected_revision=4,decision=decision.value,actor='R',reason='Observed')
    assert result is svc.revisions.review.return_value

def test_stale_inspection():
    svc=ManualReviewService(Mock());svc.revisions=Mock();svc.revisions.current.return_value.revision=5
    with pytest.raises(StaleBehaviourRevision):svc.inspect(T)
    svc.revisions.validate.assert_not_called()

def test_queue_status():
    svc=ManualReviewService(Mock());svc.metadata=Mock()
    a,b=Mock(),Mock();a.status=ValidationStatus.PENDING;b.status=ValidationStatus.APPROVED
    svc.metadata.list.return_value=(a,b)
    assert svc.queue(1,2)==(a,)
    assert svc.queue(1,2,status=None)==(a,b)

def test_reopen_preserves_fields_and_uses_journal():
    svc=ManualReviewService(Mock());svc.session.begin_nested=Mock(return_value=__import__('contextlib').nullcontext());svc.revisions=Mock()
    svc.revisions._lock=Mock()
    svc.revisions._authorized.return_value=__import__('contextlib').nullcontext()
    event=svc.revisions._lock.return_value;event.id=3;event.validation_status='approved'
    svc.decide(ReviewRequest(T,ReviewDecision.REOPEN,'R','Recheck',True))
    assert event.validation_status=='pending'
    svc.revisions._record.assert_called_once_with(event,'correct','R','Recheck',svc.revisions._state.return_value)

def test_pending_cannot_reopen():
    svc=ManualReviewService(Mock());svc.session.begin_nested=Mock(return_value=__import__('contextlib').nullcontext());svc.revisions=Mock()
    svc.revisions._lock=Mock()
    svc.revisions._lock.return_value.validation_status='pending'
    with pytest.raises(InvalidAnnotationError):svc.decide(ReviewRequest(T,ReviewDecision.REOPEN,'R','Recheck',True))
    svc.revisions._record.assert_not_called()
