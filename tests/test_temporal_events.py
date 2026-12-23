import pytest
from src.behaviour.contracts import ModelSpec, BehaviourLabel, TargetKind, ModelCandidate, ThresholdPolicy, RecognitionError
from src.behaviour.recognition import RecognitionResult
from src.behaviour.temporal_events import TemporalPolicy, generate_events

SPEC=ModelSpec(1,'demo','1','synthetic',(BehaviourLabel(1,'WALK',1,TargetKind.INDIVIDUAL),BehaviourLabel(2,'PHONE',1,TargetKind.INDIVIDUAL)))
def result(*rows):
    return RecognitionResult(SPEC,1,1,'a'*64,'b'*64,(1,),0,20,ThresholdPolicy(),tuple(ModelCandidate(*r) for r in rows))
def test_hysteresis():
    e,=generate_events([result((1,0,1,.8),(1,1,2,.5),(1,2,3,.2))]); assert e.candidate.end==2; assert e.candidate.score==pytest.approx(.65); assert not e.eligible_for_training

def test_gap():
    assert len(generate_events([result((1,0,1,.9),(1,2,3,.9))],default=TemporalPolicy(max_gap=2)))==2

def test_multilabel():
    assert len(generate_events([result((1,0,2,.9),(2,0,2,.9))]))==2

def test_min_duration():
    assert not generate_events([result((1,0,1,.9))],default=TemporalPolicy(min_duration=2))

def test_point():
    e,=generate_events([result((1,1,1,.9))]); assert e.candidate.start==e.candidate.end

def test_overlap():
    with pytest.raises(RecognitionError): generate_events([result((1,0,2,.9),(1,1,3,.9))])

def test_duplicate():
    r=result((1,0,1,.9))
    with pytest.raises(RecognitionError): generate_events([r,r])

def test_override():
    assert not generate_events([result((1,0,1,.7))],{1:TemporalPolicy(enter=.8)})

def test_smoothing():
    e,=generate_events([result((1,0,1,.9),(1,1,2,.2))],default=TemporalPolicy(smoothing=2)); assert e.candidate.end==2

def test_provenance():
    e,=generate_events([result((1,0,1,.9))]); assert e.input_hashes==('b'*64,) and e.model==SPEC and len(e.evidence)==1

@pytest.mark.parametrize('kwargs',[{'enter':.2,'exit':.4},{'smoothing':0},{'max_gap':-1},{'enter':float('nan')}])
def test_invalid_policy(kwargs):
    with pytest.raises(RecognitionError): TemporalPolicy(**kwargs)
