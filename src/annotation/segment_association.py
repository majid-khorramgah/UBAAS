"""Pure spatial segment timing contracts. All times are source-video seconds."""
from dataclasses import dataclass
from enum import Enum

from .domain import BehaviourDomainError, _id, _number


def validate_interval(start, end, *, positive=False):
    _number(start, "start time")
    _number(end, "end time")
    if not 0 <= start <= end or (positive and start == end):
        raise BehaviourDomainError("Invalid spatial/behaviour interval")


@dataclass(frozen=True, slots=True)
class SegmentWindow:
    segment_id: int
    video_id: int
    start_time: float
    end_time: float
    location_name: str
    city: str | None = None
    country: str | None = None

    def __post_init__(self):
        _id(self.segment_id, "segment ID")
        _id(self.video_id, "video ID")
        validate_interval(self.start_time, self.end_time, positive=True)
        for key, limit, required in (("location_name", 200, True), ("city", 100, False), ("country", 100, False)):
            value = getattr(self, key)
            if value is None and not required:
                continue
            if (not isinstance(value, str) or (required and not value.strip()) or len(value) > limit
                    or "\x00" in value or any(0xD800 <= ord(c) <= 0xDFFF for c in value)):
                raise BehaviourDomainError(f"Invalid {key}")

    def contains(self, start, end, *, explicit=False):
        """Automatic point events use half-open windows; explicit end points
        retain the inclusive endpoint convention of the legacy annotation API."""
        validate_interval(start, end)
        if start == end and not explicit:
            return self.start_time <= start < self.end_time
        return self.start_time <= start <= end <= self.end_time

    def intersects(self, start, end):
        validate_interval(start, end)
        if start == end:
            return self.contains(start, end)
        return max(start, self.start_time) < min(end, self.end_time)


class SegmentResolutionStatus(str, Enum):
    UNIQUE = "unique"
    AMBIGUOUS = "ambiguous"
    CROSSES_BOUNDARY = "crosses_boundary"
    NO_MATCH = "no_match"


@dataclass(frozen=True, slots=True)
class SegmentResolution:
    status: SegmentResolutionStatus
    candidates: tuple[SegmentWindow, ...]
    overlapping: tuple[SegmentWindow, ...]

    @property
    def selected_segment_id(self):
        return self.candidates[0].segment_id if self.status is SegmentResolutionStatus.UNIQUE else None


def resolve_segments(video_id, start, end, segments) -> SegmentResolution:
    """Find full containment, never clip, split, or choose among full matches."""
    _id(video_id, "video ID")
    validate_interval(start, end)
    windows = tuple(segments)
    if any(not isinstance(window, SegmentWindow) for window in windows):
        raise BehaviourDomainError("Expected SegmentWindow records")
    if len({window.segment_id for window in windows}) != len(windows):
        raise BehaviourDomainError("Duplicate segment ID")
    matches = tuple(sorted((window for window in windows if window.video_id == video_id
                            and window.intersects(start, end)),
                           key=lambda window: (window.start_time, window.end_time, window.segment_id)))
    contained = tuple(window for window in matches if window.contains(start, end))
    status = (SegmentResolutionStatus.UNIQUE if len(contained) == 1 else
              SegmentResolutionStatus.AMBIGUOUS if len(contained) > 1 else
              SegmentResolutionStatus.CROSSES_BOUNDARY if matches else SegmentResolutionStatus.NO_MATCH)
    return SegmentResolution(status, contained, matches)


@dataclass(frozen=True, slots=True)
class SegmentLinkSnapshot:
    event_id: int
    project_id: int
    video_id: int
    segment_id: int | None
    recorded_segment: SegmentWindow | None
