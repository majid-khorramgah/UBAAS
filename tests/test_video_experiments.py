from dataclasses import replace
import pytest
import torch
from src.behaviour import RGBCrop, TrackSample, FrameSample, RecognitionWindow, ModelSpec, BehaviourLabel, TargetKind, Modality, recognize, RecognitionError
from src.behaviour.video_experiments import VideoConfig, video_tensor, masked_multilabel_loss, RGBVideoRecognizer, build_r3d

@pytest.fixture
def window():
    crop=RGBCrop(4,4,bytes([128]*48))
    return RecognitionWindow(1,1,'a'*64,(1,),0,1,tuple(FrameSample(i,i*.1,(TrackSample(1,(0,0,1,1),crop),)) for i in range(4)))

def test_tensor(window):
    assert video_tensor(window,VideoConfig(4,32)).shape==(3,4,32,32)

def test_missing(window):
    with pytest.raises(RecognitionError): video_tensor(replace(window,frames=(FrameSample(0,0),)+window.frames[1:]),VideoConfig(4,32))

def test_gap(window):
    with pytest.raises(RecognitionError): video_tensor(window,VideoConfig(4,32,.05))

def test_mask():
    x=torch.zeros(1,2,requires_grad=True)
    masked_multilabel_loss(x,torch.tensor([[1.,float('nan')]]),torch.tensor([[True,False]])).backward()
    assert x.grad[0,1]==0 and x.grad[0,0]<0

def test_empty_mask():
    with pytest.raises(RecognitionError): masked_multilabel_loss(torch.zeros(1),torch.zeros(1),torch.zeros(1,dtype=torch.bool))

def test_recognizer(window):
    spec=ModelSpec(1,'rgb','v1','r3d-experiment',(BehaviourLabel(1,'WALK',1,TargetKind.INDIVIDUAL),BehaviourLabel(2,'PHONE',1,TargetKind.INDIVIDUAL)),(Modality.RGB,),4)
    model=torch.nn.Sequential(torch.nn.AdaptiveAvgPool3d(1),torch.nn.Flatten(),torch.nn.Linear(3,2))
    result=recognize(RGBVideoRecognizer(spec,model,VideoConfig(4,32)),window)
    assert len(result.candidates)==2 and not result.eligible_for_training

def test_r3d():
    model=build_r3d(2).eval()
    with torch.inference_mode(): assert model(torch.zeros(1,3,4,32,32)).shape==(1,2)
