from dataclasses import replace
import pytest
from src.learning.experiments import Sample, Strategy, run_synthetic

def data():
    def make(prefix,n):
        return tuple(Sample(f'{prefix}{i}',prefix,f'{prefix}{i%3}',(float(i%2),float(i)),i%2) for i in range(n))
    return make('a',4),make('b',8),make('c',6)

@pytest.mark.parametrize('strategy',list(Strategy))
def test_strategy(strategy):
    r=run_synthetic(*data(),strategy=strategy,budget=5,batch_size=2)
    assert [p.budget for p in r.curve]==[0,2,4,5]
    assert len(set(r.curve[-1].selected))==5
    assert all(0<=p.f1<=1 for p in r.curve)
    assert not r.eligible_for_training
    assert r==run_synthetic(*data(),strategy=strategy,budget=5,batch_size=2)

@pytest.mark.parametrize('field',['group','video','key'])
def test_leakage(field):
    a,b,c=data(); c=(replace(c[0],**{field:getattr(a[0],field)}),)+c[1:]
    with pytest.raises(ValueError): run_synthetic(a,b,c,budget=1)

@pytest.mark.parametrize('kwargs',[{'budget':9},{'budget':-1},{'batch_size':0},{'seed':-1},{'weights':(0,0,0)},{'strategy':'random'}])
def test_invalid(kwargs):
    with pytest.raises(ValueError): run_synthetic(*data(),**({'budget':2}|kwargs))

def test_zero_budget():
    assert len(run_synthetic(*data(),budget=0).curve)==1

def test_pool_labels_not_used_for_first_selection():
    a,b,c=data(); flipped=tuple(replace(s,label=1-s.label) for s in b)
    assert run_synthetic(a,b,c,budget=1).curve[-1].selected==run_synthetic(a,flipped,c,budget=1).curve[-1].selected
