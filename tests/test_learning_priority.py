from dataclasses import replace
import pytest
from src.learning.priority import PriorityPolicy, rank_items
from src.learning.review_queue import ReviewQueue
from test_learning_review_queue import add, proposal

@pytest.fixture
def items():
    q=ReviewQueue(1)
    return [add(q,proposal(1,0)),add(q,proposal(1,2)),add(q,proposal(2,0))]

def test_diversity(items):
    r=rank_items(items,policy=PriorityPolicy(0,1,0))
    assert [x.item for x in r]==[items[2],items[0],items[1]]
    assert [x.diversity for x in r]==[1,.5,.5]

def test_uncertainty(items):
    rows=[replace(i,score=s) for i,s in zip(items,[.9,.5,.1])]
    r=rank_items(rows,policy=PriorityPolicy(1,0,0))
    assert r[0].item==rows[1] and r[0].uncertainty==1

def test_importance(items):
    r=rank_items(items,policy=PriorityPolicy(0,0,1),importance={1:.8})
    assert all(x.priority==.8 and not x.eligible_for_training for x in r)

def test_boundary(items):
    r=rank_items([replace(items[0],score=.7)],policy=PriorityPolicy(1,0,0,.7))
    assert r[0].priority==1

def test_queue_integration():
    q=ReviewQueue(1); a=add(q); b=add(q,proposal(2))
    assert q.ranked(limit=1)[0].item==a
    assert q.snapshot()==(a,b)

def test_empty(): assert rank_items([])==()

def test_duplicate(items):
    with pytest.raises(ValueError): rank_items([items[0]]*2)

def test_mixed(items):
    with pytest.raises(ValueError): rank_items([items[0],replace(items[1],project_id=2)])

@pytest.mark.parametrize('args',[(0,0,0),(-1,1,1),(float('nan'),1,1),(1,1,1,0),(True,1,1)])
def test_bad_policy(args):
    with pytest.raises(ValueError): PriorityPolicy(*args)

@pytest.mark.parametrize('kw',[{'limit':0},{'limit':True},{'importance':{1:2}},{'importance':{True:.5}}])
def test_bad_args(items,kw):
    with pytest.raises(ValueError): rank_items(items,**kw)

def test_bad_score(items):
    with pytest.raises(ValueError): rank_items([replace(items[0],score=float('nan'))])
