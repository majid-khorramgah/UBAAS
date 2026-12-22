"""Pure image-plane trajectory calculations. No identity or behaviour inference."""
from dataclasses import dataclass
from math import atan2, degrees, hypot, isfinite
from typing import Iterable

from src.trajectory.models import TrajectoryPointData, _integer, _number


def centre_point(x1, y1, x2, y2, *, width=None, height=None):
    """Centre of a valid XYXY box in continuous original-image pixels."""
    x1, y1, x2, y2 = (_number(v, "box coordinate") for v in (x1, y1, x2, y2))
    if not (x1 < x2 and y1 < y2):
        raise ValueError("Bounding box must have positive width and height.")
    if (width is None) != (height is None):
        raise ValueError("Provide both image dimensions or neither.")
    if width is not None:
        _integer(width, "width", 1)
        _integer(height, "height", 1)
        if x2 > width or y2 > height:
            raise ValueError("Bounding box outside the original image.")
    # Avoid overflow from adding two large finite coordinates.
    return x1 + (x2 - x1) / 2, y1 + (y2 - y1) / 2


def point_from_box(*, frame_number, timestamp, coordinates, source,
                   observation_id=None, box_revision_id=None, confidence=None,
                   width=None, height=None):
    """Build a non-persisted point with original source provenance."""
    if not isinstance(coordinates, (tuple, list)) or len(coordinates) != 4:
        raise ValueError("Expected four XYXY coordinates.")
    if source not in ("tracking_observation", "research_box"):
        raise ValueError("Centre extraction requires explicit box provenance.")
    x, y = centre_point(*coordinates, width=width, height=height)
    return TrajectoryPointData(frame_number=frame_number, timestamp=timestamp, x=x, y=y,
                               source=source, observation_id=observation_id,
                               box_revision_id=box_revision_id, confidence=confidence)


@dataclass(frozen=True)
class MotionPolicy:
    """Adjacent observations only by default; never interpolate missing points."""
    max_frame_gap: int = 1
    stationary_threshold_px: float = 0.0

    def __post_init__(self):
        _integer(self.max_frame_gap, "max_frame_gap", 1)
        object.__setattr__(self, "stationary_threshold_px",
                           _number(self.stationary_threshold_px, "stationary_threshold_px"))


@dataclass(frozen=True)
class MotionSegment:
    start_frame: int
    end_frame: int
    start_timestamp: float
    end_timestamp: float
    frame_gap: int
    elapsed_seconds: float
    status: str
    dx_pixels: float | None
    dy_pixels: float | None
    distance_pixels: float | None
    speed_pixels_per_second: float | None
    direction_degrees: float | None
    unit_dx: float | None
    unit_dy: float | None


def motion_between(previous: TrajectoryPointData, current: TrajectoryPointData,
                   *, policy: MotionPolicy = MotionPolicy()) -> MotionSegment:
    """Average image displacement of an observed pair, not body orientation.

    Angles use image coordinates: 0 right, 90 down, 180 left, 270 up.
    No motion metrics are calculated across a gap larger than the policy.
    """
    if not isinstance(previous, TrajectoryPointData) or not isinstance(current, TrajectoryPointData):
        raise TypeError("Expected TrajectoryPointData endpoints.")
    if not isinstance(policy, MotionPolicy):
        raise TypeError("Expected MotionPolicy.")
    frames = current.frame_number - previous.frame_number
    elapsed = current.timestamp - previous.timestamp
    if frames <= 0 or elapsed <= 0:
        raise ValueError("Points must have strictly increasing frames and timestamps.")
    base = dict(start_frame=previous.frame_number, end_frame=current.frame_number,
                start_timestamp=previous.timestamp, end_timestamp=current.timestamp,
                frame_gap=frames, elapsed_seconds=elapsed)
    if frames > policy.max_frame_gap:
        return MotionSegment(**base, status="gap", dx_pixels=None, dy_pixels=None,
                             distance_pixels=None, speed_pixels_per_second=None,
                             direction_degrees=None, unit_dx=None, unit_dy=None)
    dx, dy = current.x - previous.x, current.y - previous.y
    distance = hypot(dx, dy)
    speed = distance / elapsed
    if not isfinite(distance) or not isfinite(speed):
        raise ValueError("Motion magnitude outside supported numeric range.")
    stationary = distance <= policy.stationary_threshold_px
    angle = degrees(atan2(dy, dx)) % 360.0 if not stationary else None
    if angle == 360.0:  # Float rounding for extremely small negative angles.
        angle = 0.0
    # Threshold suppresses direction only, not the measured displacement/speed.
    return MotionSegment(**base, status="stationary" if stationary else "moving",
                         dx_pixels=dx, dy_pixels=dy, distance_pixels=distance,
                         speed_pixels_per_second=speed,
                         direction_degrees=angle,
                         unit_dx=None if stationary else dx / distance,
                         unit_dy=None if stationary else dy / distance)


def calculate_motion(points: Iterable[TrajectoryPointData],
                     *, policy: MotionPolicy = MotionPolicy()) -> tuple[MotionSegment, ...]:
    """Evaluate consecutive input points in strict chronological order."""
    if not isinstance(policy, MotionPolicy):
        raise TypeError("Expected MotionPolicy.")
    previous = None
    segments = []
    for current in points:
        if not isinstance(current, TrajectoryPointData):
            raise TypeError("Expected TrajectoryPointData.")
        if previous is not None:
            segments.append(motion_between(previous, current, policy=policy))
        previous = current
    return tuple(segments)
