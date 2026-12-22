"""Value objects for the nominal constant-frame-rate image coordinate model."""
from dataclasses import dataclass
from math import isfinite
from numbers import Real


def _number(value, name):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a finite real number.")
    try:
        value = float(value)
    except OverflowError as exc:
        raise ValueError(f"{name} is outside the supported numeric range.") from exc
    if not isfinite(value) or value < 0:
        raise ValueError(f"{name} must be finite and nonnegative.")
    return value


def _integer(value, name, minimum=0):
    if type(value) is not int or not minimum <= value <= 2**63 - 1:
        raise ValueError(f"{name} must be an integer in range.")
    return value


@dataclass(frozen=True)
class TrajectoryPointData:
    """A validated point value, not an approval or persistence command."""
    frame_number: int
    timestamp: float
    x: float
    y: float
    source: str
    observation_id: int | None = None
    box_revision_id: int | None = None
    confidence: float | None = None

    def __post_init__(self):
        _integer(self.frame_number, "frame_number")
        for field in ("timestamp", "x", "y"):
            object.__setattr__(self, field, _number(getattr(self, field), field))
        for field in ("observation_id", "box_revision_id"):
            value = getattr(self, field)
            if value is not None:
                _integer(value, field, 1)
        if self.confidence is not None:
            confidence = _number(self.confidence, "confidence")
            if confidence > 1:
                raise ValueError("confidence exceeds 1.")
            object.__setattr__(self, "confidence", confidence)
        valid = (
            self.source == "manual" and self.observation_id is None and self.box_revision_id is None and self.confidence is None
            or self.source == "tracking_observation" and self.observation_id is not None and self.box_revision_id is None
            or self.source == "research_box" and self.observation_id is None and self.box_revision_id is not None and self.confidence is None
        )
        if not valid:
            raise ValueError("Source and provenance fields are inconsistent.")

    def validate_in_video(self, *, fps, width, height, duration, track_start, track_end):
        """Check nominal CFR time, pixel bounds and inclusive Track interval.

        The convention is continuous edge coordinates [0,width] x [0,height],
        matching XYXY research geometry. Source DB scope is a separate check
        for the future ingestion service.
        """
        fps = _number(fps, "fps")
        duration = _number(duration, "duration")
        width = _integer(width, "width", 1)
        height = _integer(height, "height", 1)
        start = _number(track_start, "track_start")
        end = _number(track_end, "track_end")
        if fps <= 0 or duration <= 0 or not start <= end <= duration:
            raise ValueError("Invalid video or Track metadata.")
        nominal = self.frame_number / fps
        if not isfinite(nominal) or self.timestamp != nominal:
            raise ValueError("Timestamp must equal nominal frame_number / fps.")
        if not start <= self.timestamp <= end or self.timestamp >= duration:
            raise ValueError("Point outside Track or video.")
        if not (self.x <= width and self.y <= height):
            raise ValueError("Point outside original image.")
        return self
