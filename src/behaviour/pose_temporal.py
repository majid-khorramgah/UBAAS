"""COCO pose extraction and supervised, single-track temporal classification."""
from hashlib import sha256
from pathlib import Path
from copy import deepcopy
import numpy as np
import torch
from torch import nn
from .contracts import (RecognitionError, Keypoint, Pose, RGBCrop, ModelSpec,
    Modality, TargetKind, ModelCandidate, unit, digest)
from .clip_extraction import PoseExtractorSpec
from .baselines import ReviewedExample, check_split
from src.annotation.domain import EventKind

SCHEMA = 'coco17-crop-normalized-v1'

class YoloPoseExtractor:
    """Local trusted weights only; ambiguous multi-person crops are abstentions."""
    def __init__(self, path, expected_sha256, version, device='cpu', min_score=.25):
        digest(expected_sha256, 'Weights hash')
        unit(min_score, 'Joint threshold')
        path = Path(path)
        if not path.is_file() or sha256(path.read_bytes()).hexdigest() != expected_sha256:
            raise RecognitionError('Missing or mismatched pose checkpoint')
        from ultralytics import YOLO
        self._model = YOLO(str(path), task='pose')
        if self._model.task != 'pose':
            raise RecognitionError('Expected pose model')
        self._spec = PoseExtractorSpec('ultralytics-yolo-pose', version, SCHEMA, 17, expected_sha256)
        self.device, self.min_score = device, min_score

    @property
    def spec(self):
        return self._spec

    def extract(self, crop):
        if not isinstance(crop, RGBCrop):
            raise RecognitionError('Expected RGB crop')
        bgr = np.frombuffer(crop.pixels, np.uint8).reshape(crop.height,crop.width,3)[:,:,::-1].copy()
        results = self._model.predict(bgr, device=self.device, verbose=False)
        if len(results) != 1:
            raise RecognitionError('Expected one image result')
        kp = results[0].keypoints
        if kp is None or len(kp.data) != 1:
            return None
        if kp.conf is None:
            raise RecognitionError('Missing keypoint confidence')
        return decode_pose(kp.xyn.detach().cpu().numpy(), kp.conf.detach().cpu().numpy(), self.min_score)

def decode_pose(xy, scores, threshold=.25):
    unit(threshold, 'Joint threshold')
    xy, scores = np.asarray(xy), np.asarray(scores)
    if xy.shape != (1,17,2) or scores.shape != (1,17):
        raise RecognitionError('Expected COCO17 keypoints')
    points = []
    for (x,y),s in zip(xy[0],scores[0]):
        valid = np.isfinite([x,y,s]).all() and 0 <= x <= 1 and 0 <= y <= 1 and threshold <= s <= 1 and s > 0
        points.append(Keypoint(float(x),float(y),float(s)) if valid else None)
    return Pose(SCHEMA,tuple(points)) if any(p is not None for p in points) else None

def sequence(window, spec):
    if window.project_id != spec.project_id or len(window.track_ids)!=1 or len(window.frames)>256:
        raise RecognitionError('Expected bounded single-track window in model project')
    rows=[]; times=[]; previous=window.start
    for f in window.frames:
        row=np.zeros(70,dtype=np.float32)
        row[-2]=f.timestamp-window.start; row[-1]=f.timestamp-previous; previous=f.timestamp
        if f.tracks and f.tracks[0].pose is not None:
            pose=f.tracks[0].pose
            if pose.schema!=SCHEMA or len(pose.points)!=17:
                raise RecognitionError('Incompatible pose schema')
            for i,p in enumerate(pose.points):
                if p is not None:
                    row[4*i:4*i+4]=[p.x,p.y,p.score,1]
            times.append(f.timestamp)
        rows.append(row)
    if len(times)<max(2,spec.min_frames) or not np.isfinite(rows).all():
        raise RecognitionError('Insufficient valid pose evidence')
    return torch.tensor(np.stack(rows)), times

class TemporalNet(nn.Module):
    def __init__(self, labels, hidden=32):
        super().__init__()
        self.gru=nn.GRU(70,hidden,batch_first=True)
        self.head=nn.Linear(hidden,labels)
    def forward(self,x):
        _,h=self.gru(x)
        return self.head(h[-1])

class TemporalRecognizer:
    def __init__(self,spec,net,training):
        self._spec=spec
        self._net=deepcopy(net).eval()
        self.training=tuple(training)
    @property
    def spec(self): return self._spec
    def predict(self,window):
        x,times=sequence(window,self.spec)
        with torch.inference_mode():
            scores=self._net(x.unsqueeze(0).to(next(self._net.parameters()).device)).sigmoid()[0].cpu().tolist()
        return tuple(ModelCandidate(l.category_id,times[0],times[-1],float(s)) for l,s in zip(self.spec.labels,scores))

def train_temporal(spec, examples, validation, *, epochs=10, seed=42, device='cpu'):
    if not isinstance(spec,ModelSpec) or spec.weights_sha256 is not None or spec.modalities!=(Modality.POSE,) or spec.pose_schema!=SCHEMA or any(l.target is not TargetKind.INDIVIDUAL or EventKind.DURATION not in l.kinds for l in spec.labels):
        raise RecognitionError('Expected individual duration pose labels')
    if type(epochs) is not int or not 1<=epochs<=1000 or not examples or not validation:
        raise RecognitionError('Explicit bounded training and validation required')
    check_split(examples,validation)
    ids=[l.category_id for l in spec.labels]
    def prepare(items):
        out=[]; seen=set()
        for e in items:
            if not isinstance(e,ReviewedExample) or e.approved is not True or e.window.content_sha256 in seen or set(dict(e.labels))-set(ids):
                raise RecognitionError('Invalid or duplicate approved example')
            seen.add(e.window.content_sha256)
            x,_=sequence(e.window,spec); labels=dict(e.labels)
            out.append((x.to(device),torch.tensor([labels.get(i,0) for i in ids],dtype=torch.float32,device=device),torch.tensor([i in labels for i in ids],dtype=torch.bool,device=device)))
        return out
    train=prepare(examples); valid=prepare(validation)
    for i in ids:
        if {dict(e.labels)[i] for e in examples if i in dict(e.labels)}!={0,1}:
            raise RecognitionError('Each trained label requires explicit positive and negative examples')
    torch.manual_seed(seed)
    net=TemporalNet(len(ids)).to(device); opt=torch.optim.Adam(net.parameters(),lr=.001)
    loss=nn.BCEWithLogitsLoss(reduction='none')
    for _ in range(epochs):
        net.train()
        for x,y,m in train:
            opt.zero_grad(); value=loss(net(x.unsqueeze(0))[0],y)[m].mean(); value.backward(); opt.step()
    net.eval()
    with torch.inference_mode():
        validation_loss=float(torch.stack([loss(net(x.unsqueeze(0))[0],y)[m].mean() for x,y,m in valid]).mean())
    if not np.isfinite(validation_loss): raise RecognitionError('Nonfinite validation loss')
    return TemporalRecognizer(spec,net,[e.review_reference for e in examples]), validation_loss
