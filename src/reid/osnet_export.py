"""Strict, offline OSNet x1.0 checkpoint to torch.export conversion."""
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
import hashlib
import io
import json
import pickle
import re

from .osnet import OSNetConfig, OSNetExtractor

ARCHITECTURE = 'osnet_x1_0'
ARCHITECTURE_SOURCE_SHA256 = 'c7c1c29187d6330f859c91da229271531920464c7011aec13842a086b2263cae'
MAX_CHECKPOINT_BYTES = 128 * 1024 * 1024
_ATOL, _RTOL = 1e-5, 1e-4


@dataclass(frozen=True)
class OSNetExportConfig:
    checkpoint: Path
    checkpoint_sha256: str
    output: Path
    version: str
    device: str = 'cpu'

    def __post_init__(self):
        object.__setattr__(self, 'checkpoint', Path(self.checkpoint))
        object.__setattr__(self, 'output', Path(self.output))
        if not isinstance(self.checkpoint_sha256, str) or not re.fullmatch(r'[0-9a-fA-F]{64}', self.checkpoint_sha256):
            raise ValueError('Expected a trusted checkpoint SHA-256')
        OSNetConfig(self.output, '0'*64, self.version, self.device)
        if self.checkpoint.resolve() == self.output.resolve():
            raise ValueError('Checkpoint and export must differ')

    @property
    def manifest(self):
        return self.output.with_suffix(self.output.suffix + '.json')


def build_osnet_x1_0():
    """Actual upstream OSNet model, with no dataset-specific classifier or downloads."""
    from torch import nn
    from ._vendor.osnet import OSNet, OSBlock
    model = OSNet(num_classes=1, blocks=[OSBlock]*3, layers=[2]*3,
                  channels=[64, 256, 384, 512], feature_dim=512)
    model.classifier = nn.Identity()
    return model.eval()


def _verified_bytes(path, expected):
    with Path(path).open('rb') as handle:
        data = handle.read(MAX_CHECKPOINT_BYTES+1)
    if not data or len(data) > MAX_CHECKPOINT_BYTES:
        raise ValueError('Checkpoint exceeds size limit or is empty')
    digest = hashlib.sha256(data).hexdigest()
    if digest != expected.lower():
        raise ValueError('Checkpoint SHA-256 mismatch')
    return data


def load_osnet_checkpoint(config):
    """Load only validated tensor weights, never a pickled model or partial backbone."""
    import torch
    if not isinstance(config, OSNetExportConfig):
        raise ValueError('Expected OSNetExportConfig')
    data = _verified_bytes(config.checkpoint, config.checkpoint_sha256)
    try:
        raw = torch.load(io.BytesIO(data), map_location='cpu', weights_only=True)
    except pickle.UnpicklingError as exc:
        raise ValueError('Safe checkpoint loading failed; for the official legacy checkpoint, use scripts.repack_osnet_checkpoint in the separate documented environment') from exc
    state = raw.get('state_dict', raw) if isinstance(raw, Mapping) else raw
    if not isinstance(state, Mapping) or not state or any(not isinstance(k, str) for k in state):
        raise ValueError('Expected checkpoint tensor state_dict')
    normalized = {}
    for key, value in state.items():
        key = key.removeprefix('module.')
        if key in normalized or not isinstance(value, torch.Tensor):
            raise ValueError('Duplicate key or non-tensor state_dict entry')
        normalized[key] = value
    # The training classifier is intentionally not the embedding output.
    ignored = sorted(k for k in ('classifier.weight', 'classifier.bias') if k in normalized)
    if ignored and len(ignored) != 2:
        raise ValueError('Incomplete classifier head')
    if ignored:
        weight, bias = normalized['classifier.weight'], normalized['classifier.bias']
        if (weight.ndim != 2 or weight.shape[1] != 512 or weight.shape[0] <= 0
                or bias.shape != (weight.shape[0],)):
            raise ValueError('Unexpected OSNet classifier geometry')
        for key in ignored:
            normalized.pop(key)
    model = build_osnet_x1_0()
    expected = model.state_dict()
    missing, unexpected = sorted(set(expected)-set(normalized)), sorted(set(normalized)-set(expected))
    if missing or unexpected:
        raise ValueError(f'Incomplete/incompatible OSNet feature state: missing={missing[:10]}, unexpected={unexpected[:10]}')
    for key, tensor in normalized.items():
        target = expected[key]
        if tensor.shape != target.shape or tensor.dtype != target.dtype:
            raise ValueError(f'Incompatible feature tensor: {key}')
        if tensor.is_floating_point() and not torch.isfinite(tensor).all():
            raise ValueError(f'Nonfinite feature tensor: {key}')
        if key.endswith('running_var') and (tensor < 0).any():
            raise ValueError(f'Negative batchnorm running variance: {key}')
    model.load_state_dict(normalized, strict=True)
    report = {'loaded_feature_tensors': len(expected), 'ignored_classifier_keys': ignored}
    if isinstance(raw, Mapping) and 'ubaas_repack' in raw:
        provenance = raw['ubaas_repack']
        if (not isinstance(provenance, Mapping)
                or set(provenance) != {'source_sha256', 'repack_torch_version'}
                or not isinstance(provenance['source_sha256'], str)
                or not re.fullmatch(r'[0-9a-f]{64}', provenance['source_sha256'])
                or not isinstance(provenance['repack_torch_version'], str)
                or not provenance['repack_torch_version']):
            raise ValueError('Invalid repack provenance')
        report['repack'] = dict(provenance)
    return model, report


def _probes(device):
    import torch
    # Three deterministic non-person test tensors; no user imagery/identity data.
    generator = torch.Generator(device='cpu').manual_seed(92)
    return tuple(x.to(device) for x in (
        torch.zeros(1, 3, 256, 128),
        torch.rand((1, 3, 256, 128), generator=generator)*2-1,
        torch.linspace(-2, 2, 3*256*128).reshape(1, 3, 256, 128),
    ))


def _validated_embedding(tensor):
    import torch
    if (not isinstance(tensor, torch.Tensor) or tensor.shape != (1, 512)
            or not tensor.is_floating_point() or not torch.isfinite(tensor).all()
            or not torch.any(tensor != 0)):
        raise ValueError('Expected finite nonzero 512-dimensional embedding')
    return tensor


def _parity(eager, exported, probes):
    import torch
    from torch.nn import functional as F
    values = []
    with torch.inference_mode():
        for x in probes:
            a, b = _validated_embedding(eager(x)), _validated_embedding(exported(x))
            torch.testing.assert_close(a, b, atol=_ATOL, rtol=_RTOL)
            values.append({'max_abs_error': float((a-b).abs().max().cpu()),
                           'cosine_similarity': float(F.cosine_similarity(a, b).clamp(-1, 1).item())})
    return values


def export_osnet(config):
    """Write a .pt2 and manifest only after strict loaded-state and parity checks.

    Uses exclusive outputs. No model files are downloaded or overwritten.
    """
    import torch
    if not isinstance(config, OSNetExportConfig):
        raise ValueError('Expected OSNetExportConfig')
    if config.output.exists() or config.manifest.exists():
        raise FileExistsError('Export or manifest already exists')
    device = torch.device(config.device)
    if device.type == 'cuda' and (not torch.cuda.is_available() or
            (device.index is not None and device.index >= torch.cuda.device_count())):
        raise ValueError('CUDA device unavailable')
    created = []
    try:
        # Reserve both output names before conversion; never delete preexisting files.
        with config.output.open('xb') as output:
            created.append(config.output)
            with config.manifest.open('x', encoding='utf-8') as manifest:
                created.append(config.manifest)
                model, weights = load_osnet_checkpoint(config)
                model = model.to(device).eval()
                probes = _probes(device)
                # Non-strict export avoids older Dynamo/Qt import-hook conflicts.
                # Numerical parity of the persisted module is a separate hard gate.
                program = torch.export.export(model, (probes[0],), strict=False)
                torch.export.save(program, output)
                output.flush()
                data = config.output.read_bytes()
                digest = hashlib.sha256(data).hexdigest()
                loaded = torch.export.load(io.BytesIO(data)).module()
                parity = _parity(model, loaded, probes)
                # Exercise the production loader and full BGR -> L2-normalized path.
                import numpy as np
                from src.detection.models import BoundingBox, FrameInput
                from .models import ObservationKey, ReIDInput
                image = np.full((256,128,3), 127, dtype=np.uint8)
                item = ReIDInput(ObservationKey(1, 'export-validation', 1, 0, 0),
                                  FrameInput(0, 0, image), BoundingBox(0, 0, 128, 256))
                with OSNetExtractor(OSNetConfig(config.output, digest, config.version, config.device)) as adapter:
                    result = adapter.extract(item)
                    unit_norm = float(np.linalg.norm(result.vector))
                    if not np.isclose(unit_norm, 1, atol=1e-7):
                        raise ValueError('Adapter returned non-unit embedding')
                report = {'schema_version': 1, 'architecture': ARCHITECTURE,
                          'architecture_source_sha256': ARCHITECTURE_SOURCE_SHA256,
                          'version': config.version, 'checkpoint_sha256': config.checkpoint_sha256.lower(),
                          'export_sha256': digest, 'torch_version': str(torch.__version__),
                          'device': str(probes[0].device), 'input_shape': [1,3,256,128],
                          'embedding_dimension': 512, 'export_strict': False, 'preprocessing': 'rgb256x128-imagenet-v1',
                          **weights, 'parity': {'atol': _ATOL, 'rtol': _RTOL, 'probes': parity},
                          'adapter_embedding_norm': unit_norm,
                          'scope': 'checkpoint and numerical export verification; not Re-ID accuracy'}
                json.dump(report, manifest, indent=2, allow_nan=False)
                manifest.write('\n')
    except BaseException:
        for path in reversed(created):
            path.unlink(missing_ok=True)
        raise
    return report
