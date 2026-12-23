from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError
import pytest
from src.learning.review_queue import ReviewQueue
from src.learning.review_actions import ReviewAction as A, Correction, ReviewConflict
from test_learning_review_queue import add, proposal

@pytest.fixture
def pair():
    q=ReviewQueue(1); return q,add(q)

def decide(q,i,action=A.ACCEPT,revision=0,**kw):
    return q.decide(i.item_id,action=action,expected_revision=revision,**dict(dict(reviewer='researcher',reason='observed video',confirmed=True),**kw))

@pytest.mark.parametrize('action',[A.ACCEPT,A.REJECT,A.UNCERTAIN,A.SKIP])
def test_actions(pair,action):
    q,i=pair; d=decide(q,i,action)
    assert d.action is action and d.revision==1 and not d.eligible_for_training
    assert q.history(i.item_id)==(d,) and q.snapshot()==(i,)
    assert q.snapshot(pending_only=True)==() and q.ranked()==()
    assert d.created_at.utcoffset().total_seconds()==0

def test_reopen(pair):
    q,i=pair; decide(q,i,A.SKIP); decide(q,i,A.REOPEN,1)
    assert q.ranked()[0].item==i
    assert decide(q,i,A.ACCEPT,2).revision==3

def test_change(pair):
    q,i=pair; raw=i.record.payload
    c=Correction(1,.2,.8,1); d=decide(q,i,A.CHANGE,correction=c)
    assert d.correction==c and i.record.payload==raw and not i.eligible_for_training

@pytest.mark.parametrize('c',[None,Correction(2,0,1,1),Correction(1,0,2,1),Correction(1,0,1,1),Correction(1,0,.5,2)])
def test_invalid_change(pair,c):
    q,i=pair
    with pytest.raises(ValueError): decide(q,i,A.CHANGE,correction=c)
    assert not q.history(i.item_id)

@pytest.mark.parametrize('kw',[{'confirmed':False},{'confirmed':1},{'reviewer':''},{'reason':' '},{'correction':Correction(1,0,.5,1)}])
def test_invalid_decision(pair,kw):
    q,i=pair
    with pytest.raises(ValueError): decide(q,i,**kw)
    assert not q.history(i.item_id)

def test_stale(pair):
    q,i=pair; decide(q,i)
    with pytest.raises(ReviewConflict): decide(q,i,A.REOPEN)
    with pytest.raises(ReviewConflict): decide(q,i,A.REJECT,1)

def test_invalid_reopen(pair):
    q,i=pair
    with pytest.raises(ReviewConflict): decide(q,i,A.REOPEN)

def test_concurrent(pair):
    q,i=pair
    def run(_):
        try: decide(q,i); return True
        except ReviewConflict: return False
    with ThreadPoolExecutor(4) as pool: assert sum(pool.map(run,range(10)))==1
    assert len(q.history(i.item_id))==1

def test_immutable(pair):
    q,i=pair; d=decide(q,i)
    with pytest.raises(FrozenInstanceError): d.reason='changed'

def test_duplicate_does_not_reopen(pair):
    q,i=pair; decide(q,i); assert add(q) is i and q.ranked()==()

def test_scope(pair):
    q,i=pair
    with pytest.raises(KeyError): decide(ReviewQueue(2),i)
