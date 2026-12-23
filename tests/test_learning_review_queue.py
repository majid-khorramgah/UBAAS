from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor
import pytest
from src.behaviour.contracts import ModelSpec, BehaviourLabel, TargetKind, ModelCandidate, ThresholdPolicy
from src.behaviour.recognition import RecognitionResult
from src.behaviour.temporal_events import generate_events
from src.learning.review_queue import ReviewQueue

SPEC = ModelSpec(1,'demo','1','synthetic',(BehaviourLabel(1,'WALK',1,TargetKind.INDIVIDUAL),))
def proposal(video=1, start=0):
    r = RecognitionResult(SPEC,1,video,'a'*64,'b'*64,(1,),0,20,ThresholdPolicy(),(ModelCandidate(1,start,start+1,.9),))
    return generate_events([r])[0]

def add(q,p=None,**kw):
    return q.enqueue(p or proposal(), **dict(dict(code_sha256='c'*64,settings={},environment={}),**kw))

def test_actual_contract():
    q=ReviewQueue(1); i=add(q)
    assert i.record.data()['kind']=='temporal' and not i.eligible_for_training
    assert q.snapshot()==(i,)

def test_duplicate():
    q=ReviewQueue(1); assert add(q) is add(q); assert len(q)==1

def test_concurrent():
    q=ReviewQueue(1)
    with ThreadPoolExecutor(4) as pool:
        rows=list(pool.map(lambda _:add(q),range(12)))
    assert len(q)==1 and all(i is rows[0] for i in rows)

def test_capacity():
    q=ReviewQueue(1,capacity=1); add(q); add(q)
    with pytest.raises(OverflowError): add(q,proposal(2))
    assert len(q)==1

def test_scope():
    with pytest.raises(ValueError): add(ReviewQueue(2))

def test_filters():
    q=ReviewQueue(1); a=add(q); b=add(q,proposal(2))
    assert q.snapshot(video_id=2)==(b,) and q.snapshot(offset=1)==(b,)
    assert q.snapshot(category_id=2)==() and q.snapshot(limit=1)==(a,)

def test_snapshot_isolated():
    q=ReviewQueue(1); i=add(q); i.record.data()['prediction'].clear()
    assert i.record.data()['prediction'] and len(q)==1

@pytest.mark.parametrize('kwargs',[{'offset':-1},{'limit':0},{'video_id':True},{'category_id':0}])
def test_bad_filter(kwargs):
    with pytest.raises(ValueError): ReviewQueue(1).snapshot(**kwargs)

@pytest.mark.parametrize('project,capacity',[(0,1),(True,1),(1,0),(1,100001)])
def test_bad_init(project,capacity):
    with pytest.raises(ValueError): ReviewQueue(project,capacity=capacity)

def test_no_evidence():
    with pytest.raises(ValueError): add(ReviewQueue(1),replace(proposal(),evidence=()))

def test_invalid_hash():
    q=ReviewQueue(1)
    with pytest.raises(ValueError): add(q,code_sha256='bad')
    assert len(q)==0
