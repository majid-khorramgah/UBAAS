from dataclasses import replace
import pytest
from src.learning.eligibility import AnnotationEvidence, assess
from src.learning.review_queue import ReviewQueue
from src.learning.review_actions import ReviewAction as A, Correction
from src.annotation.domain import ValidationStatus as V
from test_learning_review_queue import add
from test_learning_review_actions import decide

@pytest.fixture
def setup():
    q=ReviewQueue(1); i=add(q)
    a=AnnotationEvidence(1,1,1,1,'a'*64,(1,),1,1,0,1,V.APPROVED,True)
    return q,i,a

def test_match(setup):
    q,i,a=setup; decide(q,i)
    r=assess(q,i.item_id,expected_revision=1,annotation=a)
    assert r.eligible and not r.eligible_for_training

@pytest.mark.parametrize('action',[None,A.REJECT,A.SKIP,A.UNCERTAIN,A.REOPEN])
def test_block(setup,action):
    q,i,a=setup
    if action is A.REOPEN: decide(q,i); decide(q,i,A.REOPEN,1)
    elif action: decide(q,i,action)
    assert not assess(q,i.item_id,expected_revision=len(q.history(i.item_id)),annotation=a).eligible

@pytest.mark.parametrize('changes',[dict(project_id=2),dict(video_id=2),dict(video_sha256='b'*64),dict(track_ids=(2,)),dict(category_id=2),dict(definition_version=2),dict(start=.1),dict(end=.9),dict(status=V.PENDING),dict(status=V.REJECTED),dict(validated=False)])
def test_mismatch(setup,changes):
    q,i,a=setup; decide(q,i)
    assert not assess(q,i.item_id,expected_revision=1,annotation=replace(a,**changes)).eligible

def test_missing_stale(setup):
    q,i,a=setup; decide(q,i)
    assert not assess(q,i.item_id,expected_revision=1).eligible
    assert not assess(q,i.item_id,expected_revision=0,annotation=a).eligible

def test_correction(setup):
    q,i,a=setup; decide(q,i,A.CHANGE,correction=Correction(1,.2,.8,1))
    assert not assess(q,i.item_id,expected_revision=1,annotation=a).eligible
    assert assess(q,i.item_id,expected_revision=1,annotation=replace(a,start=.2,end=.8)).eligible

def test_unknown(setup):
    q,i,a=setup
    with pytest.raises(KeyError): assess(ReviewQueue(2),i.item_id,expected_revision=0,annotation=a)
