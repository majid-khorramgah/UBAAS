"""Adapter for trusted, externally exported OSNet ExportedProgram embedding models."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import io
import re
import numpy as np
from .interfaces import ReIDExtractor, ReIDError
from .models import ModelIdentity


@dataclass(frozen=True)
class OSNetConfig:
    model_path: Path
    sha256: str
    version: str
    device: str = 'cpu'
    dimension: int = 512

    def __post_init__(self):
        object.__setattr__(self, 'model_path', Path(self.model_path))
        if self.model_path.suffix.lower() != '.pt2':
            raise ValueError('Expected .pt2 exported program')
        if not isinstance(self.sha256, str) or not re.fullmatch('[a-fA-F0-9]{64}', self.sha256):
            raise ValueError('Expected SHA-256 digest')
        if not isinstance(self.version, str) or not self.version.strip():
            raise ValueError('Expected model version')
        if not isinstance(self.device, str) or not re.fullmatch(r'cpu|cuda(?::[0-9]+)?', self.device):
            raise ValueError('Expected cpu or cuda device')
        if type(self.dimension) is not int or self.dimension <= 0:
            raise ValueError('Invalid embedding dimension')


class OSNetExtractor(ReIDExtractor):
    """Load a trusted ExportedProgram export returning [1, dimension] embeddings.

    SHA-256 verifies bytes, not authenticity or safety. Never load untrusted models.
    Preprocessing: RGB, 256x128, ImageNet mean/std, float32 NCHW.
    """
    def __init__(self, config: OSNetConfig):
        if not isinstance(config, OSNetConfig):
            raise ValueError('Expected OSNetConfig')
        try:
            import torch
            self._torch = torch
            data = config.model_path.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            if digest != config.sha256.lower():
                raise ValueError('Model digest mismatch')
            device = torch.device(config.device)
            if device.type == 'cuda' and (not torch.cuda.is_available() or (device.index is not None and device.index >= torch.cuda.device_count())):
                raise ValueError('CUDA device unavailable')
            self._device = device
            program = torch.export.load(io.BytesIO(data))
            self._network = program.module()
            # Export graphs can contain device-specific operators. Do not silently
            # relocate a graph exported for another device.
            for tensor in (*self._network.parameters(), *self._network.buffers()):
                if tensor.device != torch.empty(0, device=device).device:
                    raise ValueError('Export device mismatch; re-export for target device')
            super().__init__(ModelIdentity('OSNet-ExportedProgram', config.version, digest + ':rgb256x128-imagenet-v1', config.dimension))
            self._extract(np.zeros((256, 128, 3), dtype=np.uint8))
        except Exception as exc:
            raise ReIDError('OSNet initialization failed') from exc

    def _extract(self, crop):
        import cv2
        torch = self._torch
        rgb = cv2.resize(crop[:, :, ::-1], (128, 256), interpolation=cv2.INTER_LINEAR)
        x = torch.from_numpy(rgb.copy()).to(self._device, dtype=torch.float32).permute(2, 0, 1).unsqueeze(0) / 255
        mean = x.new_tensor([.485, .456, .406]).view(1, 3, 1, 1)
        std = x.new_tensor([.229, .224, .225]).view(1, 3, 1, 1)
        with torch.inference_mode():
            y = self._network((x - mean) / std)
        if not isinstance(y, torch.Tensor) or tuple(y.shape) != (1, self.model.dimension) or not y.is_floating_point() or not torch.isfinite(y).all() or not torch.any(y != 0):
            raise ValueError('Invalid model embedding output')
        return y[0].detach().cpu().numpy()

    def _close(self):
        self._network = None
