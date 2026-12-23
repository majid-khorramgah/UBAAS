"""Tensor-only GRU checkpoint with explicit model specification and integrity check."""
from dataclasses import replace
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import torch
from .pose_temporal import TemporalNet, TemporalRecognizer, SCHEMA, RecognitionError, ModelSpec, Modality, TargetKind
from src.annotation.domain import EventKind


def _signature(spec):
    return [spec.project_id, spec.model_id, spec.version, spec.backend, spec.min_frames,
            spec.pose_schema, [m.value for m in spec.modalities],
            [[l.category_id,l.code,l.definition_version,l.target.value,[k.value for k in l.kinds],l.operational_profile] for l in spec.labels]]


def save_temporal(model, path):
    if not isinstance(model, TemporalRecognizer):
        raise RecognitionError('Expected temporal recognizer')
    net = model._net
    payload = {'schema': 1, 'spec': _signature(model.spec), 'hidden': net.gru.hidden_size,
               'training': list(model.training), 'state': {k:v.detach().cpu() for k,v in net.state_dict().items()}}
    buffer = BytesIO(); torch.save(payload, buffer); data = buffer.getvalue()
    with Path(path).open('xb') as f: f.write(data)
    return sha256(data).hexdigest()


def load_temporal(path, expected_sha256, spec, device='cpu'):
    if not isinstance(spec, ModelSpec) or spec.modalities != (Modality.POSE,) or spec.pose_schema != SCHEMA or any(l.target is not TargetKind.INDIVIDUAL or EventKind.DURATION not in l.kinds for l in spec.labels):
        raise RecognitionError('Invalid temporal model specification')
    if spec.weights_sha256 not in (None, expected_sha256):
        raise RecognitionError('Conflicting checkpoint hashes')
    with Path(path).open('rb') as f: data = f.read(64*1024*1024+1)
    if len(data)>64*1024*1024 or sha256(data).hexdigest()!=expected_sha256:
        raise RecognitionError('Checkpoint size or hash mismatch')
    payload = torch.load(BytesIO(data), map_location='cpu', weights_only=True)
    if payload['schema']!=1 or payload['spec']!=_signature(spec) or type(payload['hidden']) is not int or not 1<=payload['hidden']<=512:
        raise RecognitionError('Checkpoint specification mismatch')
    if not all(isinstance(v,torch.Tensor) and torch.isfinite(v).all() for v in payload['state'].values()):
        raise RecognitionError('Invalid model tensors')
    if not isinstance(payload['training'],list) or not all(isinstance(v,str) for v in payload['training']):
        raise RecognitionError('Invalid training references')
    net=TemporalNet(len(spec.labels),payload['hidden']); net.load_state_dict(payload['state'],strict=True)
    return TemporalRecognizer(replace(spec,weights_sha256=expected_sha256),net.to(device),payload['training'])
