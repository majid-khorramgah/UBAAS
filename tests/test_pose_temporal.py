import numpy as np
import pytest
from src.behaviour.pose_temporal import *
from src.behaviour.contracts import BehaviourLabel, FrameSample, TrackSample, RecognitionWindow
from src.behaviour.recognition import recognize

SPEC=ModelSpec(1,'gru','1','torch',(BehaviourLabel(1,'WALK',1,TargetKind.INDIVIDUAL),), (Modality.POSE,),2,pose_schema=SCHEMA)
def window(i):
    p=decode_pose(np.full((1,17,2),.5),np.ones((1,17)))
    return RecognitionWindow(1,i,f'{i:064x}',(1,),0,2,(FrameSample(0,0,(TrackSample(1,(0.,0.,1.,1.),pose=p),)),FrameSample(1,1),FrameSample(2,2,(TrackSample(1,(0.,0.,1.,1.),pose=p),))))
def example(i,y): return ReviewedExample(window(i),((1,y),),str(i),str(i),True)
def test_decode():
    s=np.ones((1,17)); s[0,0]=0
    assert decode_pose(np.full((1,17,2),.5),s).points[0] is None
@pytest.mark.parametrize('shape',[(2,17,2),(1,16,2)])
def test_invalid_shape(shape):
    with pytest.raises(RecognitionError): decode_pose(np.zeros(shape),np.ones((1,17)))
def test_gap():
    x,t=sequence(window(1),SPEC); assert t==[0,2] and x[1,:68].sum()==0 and x[2,-1]==1

def test_training():
    model,loss=train_temporal(SPEC,[example(1,0),example(2,1)],[example(3,1)],epochs=1)
    result=recognize(model,window(4)); assert len(result.candidates)==1 and not result.eligible_for_training and loss>=0

def test_leakage():
    with pytest.raises(RecognitionError): train_temporal(SPEC,[example(1,0),example(2,1)],[example(1,1)],epochs=1)
def test_missing_class():
    with pytest.raises(RecognitionError): train_temporal(SPEC,[example(1,0)],[example(3,1)],epochs=1)
