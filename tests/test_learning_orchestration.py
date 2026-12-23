from dataclasses import replace
import pytest
from src.learning.experiments import Sample
from src.learning.orchestration import TrainingConfig, run_offline

@pytest.fixture
def partitions():
    return tuple(Sample(str(i),'train','v1',(float(i),),int(i>=2)) for i in range(4)),tuple(Sample(str(i+4),'validation','v2',(float(i),),int(i>=2)) for i in range(4))

def test_run(partitions):
    r=run_offline(*partitions)
    assert r.metrics.f1==1 and r.meets_threshold and not r.approved and not r.eligible_for_training
    assert r.scaler_mean==(1.5,) and len(r.dataset_sha256)==64

def test_repeat(partitions):
    a,b=run_offline(*partitions),run_offline(*partitions)
    assert a.run_id!=b.run_id and a.dataset_sha256==b.dataset_sha256 and a.coefficients==b.coefficients

@pytest.mark.parametrize('field,value',[('group','train'),('video','v1'),('key','0'),('features',(1.,2.))])
def test_leakage(partitions,field,value):
    a,b=partitions
    with pytest.raises(ValueError): run_offline(a,(replace(b[0],**{field:value}),)+b[1:])

@pytest.mark.parametrize('kwargs',[{'seed':True},{'seed':-1},{'max_iter':0},{'threshold':float('nan')},{'minimum_f1':1.1}])
def test_config(kwargs):
    with pytest.raises(ValueError): TrainingConfig(**kwargs)

def test_threshold(partitions):
    r=run_offline(*partitions,config=TrainingConfig(threshold=1))
    assert r.metrics.f1==0 and not r.meets_threshold

def test_empty(partitions):
    with pytest.raises(ValueError): run_offline((),partitions[1])

def test_single_class(partitions):
    a,b=partitions
    with pytest.raises(ValueError): run_offline(a[:2],b)

def test_validation_not_fit(partitions):
    a,b=partitions
    r=run_offline(a,tuple(replace(s,features=(100+s.features[0],)) for s in b))
    assert r.scaler_mean==(1.5,)
