from dataclasses import replace
import pytest
from src.learning.model_versions import ModelVersions, report_digest
from src.learning.orchestration import TrainingReport, TrainingConfig, Metrics

@pytest.fixture
def report():
    return TrainingReport('a'*32,'b'*64,TrainingConfig(),4,4,Metrics(2,0,0,2),(1.,),0.,(0.,),(1.,))

def kw(rev):
    return dict(expected_revision=rev,reviewer='researcher',reason='offline review',confirmed=True)

def test_lifecycle(report):
    r=ModelVersions(1,'baseline')
    r.register(report,**kw(0))
    r.decide(1,'approve',**kw(1))
    assert r.snapshot()[1] is None
    r.decide(1,'activate',**kw(2))
    r.register(replace(report,run_id='c'*32),**kw(3))
    r.decide(2,'approve',**kw(4))
    r.decide(2,'activate',**kw(5))
    r.decide(1,'rollback',**kw(6))
    assert r.snapshot()[:2]==(7,1)
    assert r.history()[-1].previous_active==2
    assert not report.approved
    assert r.snapshot()[2][0].sha256==report_digest(report)

@pytest.mark.parametrize('action',['activate','rollback','unknown'])
def test_candidate(report,action):
    r=ModelVersions(1,'baseline'); r.register(report,**kw(0))
    with pytest.raises(ValueError): r.decide(1,action,**kw(1))
    assert r.snapshot()[:2]==(1,None)

def test_rejected(report):
    r=ModelVersions(1,'baseline'); r.register(report,**kw(0)); r.decide(1,'reject',**kw(1))
    with pytest.raises(ValueError): r.decide(1,'approve',**kw(2))

def test_threshold(report):
    r=ModelVersions(1,'baseline'); r.register(replace(report,metrics=Metrics(0,0,2,2)),**kw(0))
    with pytest.raises(ValueError): r.decide(1,'approve',**kw(1))

@pytest.mark.parametrize('field,value',[('expected_revision',1),('confirmed',False),('reviewer',''),('reason',' ')])
def test_confirmation(report,field,value):
    r=ModelVersions(1,'baseline'); args=kw(0); args[field]=value
    with pytest.raises(ValueError): r.register(report,**args)
    assert r.snapshot()==(0,None,())

@pytest.mark.parametrize('field,value',[('scaler_scale',(0.,)),('coefficients',(float('nan'),)),('validation_count',5),('dataset_sha256','bad')])
def test_invalid(report,field,value):
    with pytest.raises(ValueError): ModelVersions(1,'baseline').register(replace(report,**{field:value}),**kw(0))

def test_duplicate(report):
    r=ModelVersions(1,'baseline'); r.register(report,**kw(0))
    with pytest.raises(ValueError): r.register(report,**kw(1))

def test_rollback_never_active(report):
    r=ModelVersions(1,'baseline'); r.register(report,**kw(0)); r.decide(1,'approve',**kw(1))
    r.register(replace(report,run_id='c'*32),**kw(2)); r.decide(2,'approve',**kw(3)); r.decide(2,'activate',**kw(4))
    with pytest.raises(ValueError): r.decide(1,'rollback',**kw(5))
