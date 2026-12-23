"""RGB video experiment using TorchVision R3D-18, not a VideoMAE implementation."""
from dataclasses import dataclass
import math
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from .contracts import RecognitionError, Modality, TargetKind, ModelCandidate, ModelSpec
from src.annotation.domain import EventKind

@dataclass(frozen=True)
class VideoConfig:
    frames: int = 16
    size: int = 112
    max_gap: float = 0.5
    def __post_init__(self):
        if type(self.frames) is not int or not 2 <= self.frames <= 64 or type(self.size) is not int or not 32 <= self.size <= 224 or not math.isfinite(self.max_gap) or self.max_gap <= 0:
            raise RecognitionError('Invalid video experiment configuration')

def video_tensor(window, config=VideoConfig()):
    """Strict complete observed clip; no interpolation or fabricated missing frames."""
    if window.target_kind is not TargetKind.INDIVIDUAL or len(window.frames) != config.frames:
        raise RecognitionError('Expected fixed-length individual clip')
    if any(b.timestamp-a.timestamp > config.max_gap for a,b in zip(window.frames,window.frames[1:])):
        raise RecognitionError('Temporal gap exceeds configured limit')
    times=np.array([f.timestamp for f in window.frames]); steps=np.diff(times)
    if not np.allclose(steps,steps.mean(),rtol=.1,atol=1e-6):
        raise RecognitionError('Expected approximately uniform temporal sampling')
    frames=[]
    for frame in window.frames:
        if len(frame.tracks)!=1 or frame.tracks[0].rgb is None:
            raise RecognitionError('Missing observed RGB crop')
        crop=frame.tracks[0].rgb
        x=torch.from_numpy(np.frombuffer(crop.pixels,dtype=np.uint8).copy().reshape(crop.height,crop.width,3)).permute(2,0,1).float()/255
        frames.append(F.interpolate(x[None],size=(config.size,config.size),mode='bilinear',align_corners=False,antialias=True)[0])
    x=torch.stack(frames,dim=1)
    mean=x.new_tensor([.43216,.394666,.37645])[:,None,None,None]
    std=x.new_tensor([.22803,.22145,.216989])[:,None,None,None]
    return (x-mean)/std

def build_r3d(labels):
    """Random initialization; never downloads or claims pretrained weights."""
    from torchvision.models.video import r3d_18
    if type(labels) is not int or labels<1: raise RecognitionError('Invalid label count')
    model=r3d_18(weights=None)
    model.fc=nn.Linear(model.fc.in_features,labels)
    return model

def masked_multilabel_loss(logits, targets, known):
    if logits.shape!=targets.shape or logits.shape!=known.shape or known.dtype!=torch.bool or not known.any():
        raise RecognitionError('Invalid or empty known label mask')
    y=targets[known]
    if not torch.isfinite(logits).all() or not ((y==0)|(y==1)).all():
        raise RecognitionError('Invalid logits or known labels')
    return F.binary_cross_entropy_with_logits(logits[known],y.to(logits.dtype))

class RGBVideoRecognizer:
    def __init__(self,spec:ModelSpec,model:nn.Module,config=VideoConfig(),device='cpu'):
        if spec.modalities!=(Modality.RGB,) or spec.min_frames!=config.frames or any(l.target is not TargetKind.INDIVIDUAL or EventKind.DURATION not in l.kinds for l in spec.labels):
            raise RecognitionError('Expected individual duration RGB model specification')
        self._spec=spec; self.config=config; self.device=torch.device(device); self.model=model.to(self.device).eval()
    @property
    def spec(self): return self._spec
    def predict(self,window):
        if window.project_id!=self.spec.project_id: raise RecognitionError('Project mismatch')
        with torch.inference_mode():
            logits=self.model(video_tensor(window,self.config)[None].to(self.device))
            if logits.shape!=(1,len(self.spec.labels)) or not torch.isfinite(logits).all(): raise RecognitionError('Invalid model output')
            scores=logits.sigmoid()[0].cpu().tolist()
        return tuple(ModelCandidate(l.category_id,window.frames[0].timestamp,window.frames[-1].timestamp,s) for l,s in zip(self.spec.labels,scores))
