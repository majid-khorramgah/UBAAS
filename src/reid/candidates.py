"""Manual review proposals based on local trajectory continuity only."""
from dataclasses import dataclass
from math import hypot, isfinite
from .gallery import TrackKey


@dataclass(frozen=True)
class TrackEndpoint:
    key: TrackKey
    frame_index: int
    timestamp: float
    x: float
    y: float

    def __post_init__(self):
        if not isinstance(self.key, TrackKey) or type(self.frame_index) is not int or self.frame_index < 0:
            raise ValueError('Invalid endpoint key or frame')
        for value in (self.timestamp, self.x, self.y):
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value) or value < 0:
                raise ValueError('Invalid endpoint coordinate or time')


@dataclass(frozen=True)
class ContinuityProposal:
    previous: TrackEndpoint
    following: TrackEndpoint
    gap_seconds: float
    distance_pixels: float
    status: str = 'pending'


def propose_continuity(previous: TrackEndpoint, following: TrackEndpoint, *,
                       max_gap_seconds: float, max_distance_pixels: float):
    """Return a review-only proposal or None; thresholds must be calibrated locally.

    Endpoints must be actual last/first observations in the same fixed-camera
    coordinate system. No appearance comparison or identity assignment.
    """
    for limit in (max_gap_seconds, max_distance_pixels):
        if isinstance(limit, bool) or not isinstance(limit, (int, float)) or not isfinite(limit) or limit <= 0:
            raise ValueError('Expected positive finite threshold')
    if not isinstance(previous, TrackEndpoint) or not isinstance(following, TrackEndpoint):
        raise ValueError('Expected track endpoints')
    a, b = previous.key, following.key
    if a == b or (a.video_id, a.tracking_session_id) != (b.video_id, b.tracking_session_id):
        return None
    gap = following.timestamp - previous.timestamp
    if following.frame_index <= previous.frame_index or not 0 < gap <= max_gap_seconds:
        return None
    distance = hypot(following.x - previous.x, following.y - previous.y)
    if distance > max_distance_pixels:
        return None
    return ContinuityProposal(previous, following, gap, distance)
