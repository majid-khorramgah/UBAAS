"""Validated, backend-independent settings for the ByteTrack adapter."""
from dataclasses import dataclass, field
import math

from src.tracking.exceptions import TrackerConfigurationError


# Ultralytics serializes output IDs/classes/ordinals as float32.
# Restrict integral values to its exact, conservative representable range.
MAX_EXACT_BACKEND_ID = 2**24 - 1


@dataclass(frozen=True, slots=True)
class _MOTConfig:
    """One class per tracking execution (COCO person=0 by default).

    track_buffer is expressed in backend updates, not seconds. In the older
    Ultralytics API the adapter passes frame_rate=30 solely to preserve this
    interpretation; it does not change original frame timestamps.
    """

    track_high_thresh: float = 0.25
    track_low_thresh: float = 0.1
    new_track_thresh: float = 0.25
    track_buffer: int = 30
    match_thresh: float = 0.8
    fuse_score: bool = True
    class_id: int = 0
    emit_lifecycle: bool = field(default=False, kw_only=True)

    def __post_init__(self):
        for name in ("track_high_thresh", "track_low_thresh", "new_track_thresh", "match_thresh"):
            value = getattr(self, name)
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not 0 <= value <= 1 or not math.isfinite(value)):
                raise TrackerConfigurationError(f"{name} must be finite and between 0 and 1.")
            object.__setattr__(self, name, float(value))
        if not self.track_low_thresh < self.track_high_thresh:
            raise TrackerConfigurationError("track_low_thresh must be less than track_high_thresh.")
        if self.new_track_thresh < self.track_high_thresh:
            raise TrackerConfigurationError("new_track_thresh must be at least track_high_thresh.")
        if self.match_thresh <= 0:
            raise TrackerConfigurationError("match_thresh must be positive.")
        if (isinstance(self.track_buffer, bool) or not isinstance(self.track_buffer, int)
                or not 1 <= self.track_buffer <= 2**31 - 1):
            raise TrackerConfigurationError("track_buffer must be a positive integer in signed 32-bit range.")
        if type(self.emit_lifecycle) is not bool:
            raise TrackerConfigurationError("emit_lifecycle must be boolean.")
        if type(self.fuse_score) is not bool:
            raise TrackerConfigurationError("fuse_score must be boolean.")
        if (isinstance(self.class_id, bool) or not isinstance(self.class_id, int)
                or not 0 <= self.class_id <= MAX_EXACT_BACKEND_ID):
            raise TrackerConfigurationError("class_id must be a nonnegative exactly representable backend ID.")


@dataclass(frozen=True, slots=True)
class ByteTrackConfig(_MOTConfig):
    """Public configuration for the ByteTrack adapter."""
