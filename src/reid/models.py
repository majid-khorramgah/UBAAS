"""Immutable appearance evidence, independent of research subject identity."""
from dataclasses import dataclass
import math
import numpy as np
from src.detection.models import BoundingBox, FrameInput


def _text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError('Expected nonempty identifier')


@dataclass(frozen=True)
class ModelIdentity:
    name: str
    version: str
    fingerprint: str
    dimension: int

    def __post_init__(self):
        for value in (self.name, self.version, self.fingerprint):
            _text(value)
        if type(self.dimension) is not int or self.dimension <= 0:
            raise ValueError('Invalid embedding dimension')


@dataclass(frozen=True)
class ObservationKey:
    video_id: int
    tracking_session_id: str
    tracker_id: int
    frame_index: int
    timestamp: float

    def __post_init__(self):
        _text(self.tracking_session_id)
        for value, minimum in ((self.video_id, 1), (self.tracker_id, 0), (self.frame_index, 0)):
            if type(value) is not int or value < minimum:
                raise ValueError('Invalid observation identifier')
        if isinstance(self.timestamp, bool) or not isinstance(self.timestamp, (int, float)) or not math.isfinite(self.timestamp) or self.timestamp < 0:
            raise ValueError('Invalid timestamp')


@dataclass(frozen=True, eq=False)
class ReIDInput:
    observation: ObservationKey
    frame: FrameInput
    bbox: BoundingBox

    def crop(self) -> np.ndarray:
        if not isinstance(self.observation, ObservationKey) or not isinstance(self.frame, FrameInput) or not isinstance(self.bbox, BoundingBox):
            raise ValueError('Invalid appearance input')
        if (self.frame.frame_index, self.frame.timestamp) != (self.observation.frame_index, self.observation.timestamp):
            raise ValueError('Frame metadata mismatch')
        image = self.frame.image
        if image.dtype != np.uint8 or image.ndim != 3 or image.shape[2] != 3 or not image.size:
            raise ValueError('Expected uint8 BGR image')
        b = self.bbox
        if b.x2 > self.frame.width or b.y2 > self.frame.height:
            raise ValueError('Box outside image')
        return image[math.floor(b.y1):math.ceil(b.y2), math.floor(b.x1):math.ceil(b.x2)].copy()


@dataclass(frozen=True)
class AppearanceEmbedding:
    observation: ObservationKey
    model: ModelIdentity
    vector: tuple[float, ...]

    def __post_init__(self):
        if not isinstance(self.observation, ObservationKey) or not isinstance(self.model, ModelIdentity):
            raise ValueError('Invalid provenance')
        raw = np.asarray(self.vector)
        if raw.dtype.kind not in 'fiu' or raw.shape != (self.model.dimension,):
            raise ValueError('Invalid embedding shape or type')
        v = raw.astype(np.float64)
        if not np.isfinite(v).all():
            raise ValueError('Nonfinite embedding')
        scale = np.max(np.abs(v))
        if scale == 0:
            raise ValueError('Zero embedding')
        v = v / scale
        v = v / np.linalg.norm(v)
        object.__setattr__(self, 'vector', tuple(float(x) for x in v))


def cosine_similarity(a: AppearanceEmbedding, b: AppearanceEmbedding) -> float:
    if a.model != b.model:
        raise ValueError('Incompatible embedding models')
    return float(np.clip(np.dot(a.vector, b.vector), -1, 1))
