"""Conservative first/last observations and image-boundary entry/exit cues.

No interpolation, geographic entrance detection, or proof of a physical crossing.
"""
from dataclasses import dataclass
from typing import Iterable

from src.trajectory.models import TrajectoryPointData, _integer, _number


@dataclass(frozen=True)
class EndpointScope:
    width: int
    height: int
    fps: float
    duration: float
    track_start: float
    track_end: float

    def __post_init__(self):
        _integer(self.width, "width", 1)
        _integer(self.height, "height", 1)
        for field in ("fps", "duration", "track_start", "track_end"):
            object.__setattr__(self, field, _number(getattr(self, field), field))
        if self.fps <= 0 or self.duration <= 0 or not self.track_start <= self.track_end <= self.duration:
            raise ValueError("Invalid CFR video or Track interval.")


@dataclass(frozen=True)
class EndpointPolicy:
    """Image edge band by fraction of the respective image dimension."""
    edge_margin_fraction: float = .05
    min_normal_displacement_px: float = 1.0

    def __post_init__(self):
        margin = _number(self.edge_margin_fraction, "edge margin fraction")
        if margin >= .5:
            raise ValueError("Edge margin fraction must be below 0.5.")
        object.__setattr__(self, "edge_margin_fraction", margin)
        object.__setattr__(self, "min_normal_displacement_px",
                           _number(self.min_normal_displacement_px, "minimum normal displacement"))


@dataclass(frozen=True)
class EndpointEvidence:
    role: str  # start / end of a strictly consecutive observed fragment
    point: TrajectoryPointData
    classification: str
    near_edges: tuple[str, ...]
    candidate_edges: tuple[str, ...]
    at_track_boundary: bool
    at_video_boundary: bool
    window_limited: bool
    neighbor_frame: int | None


@dataclass(frozen=True)
class ObservationGap:
    previous_frame: int
    next_frame: int
    previous_timestamp: float
    next_timestamp: float
    missing_frame_count: int
    elapsed_seconds: float


@dataclass(frozen=True)
class ObservedFragment:
    point_count: int
    first: EndpointEvidence
    last: EndpointEvidence
    observed_span_seconds: float


@dataclass(frozen=True)
class EndpointAnalysis:
    scope: EndpointScope
    policy: EndpointPolicy
    first_frame: int
    last_frame: int | None
    point_count: int
    first_observation: EndpointEvidence | None
    last_observation: EndpointEvidence | None
    fragments: tuple[ObservedFragment, ...]
    gaps: tuple[ObservationGap, ...]


def _edge_distances(point, scope):
    return {"left": point.x, "right": scope.width - point.x,
            "top": point.y, "bottom": scope.height - point.y}


def _endpoint(point, neighbor, *, start, internal, scope, policy, window_limited):
    distances = _edge_distances(point, scope)
    edges = tuple(edge for edge, distance in distances.items()
                  if distance <= policy.edge_margin_fraction * (
                      scope.width if edge in ("left", "right") else scope.height))
    # Actual nominal frame availability: video duration is an exclusive bound.
    # A Track boundary alone is not evidence that a pedestrian crossed an edge.
    at_video = point.frame_number == 0 if start else (point.frame_number + 1) / scope.fps >= scope.duration
    at_track = point.timestamp == (scope.track_start if start else scope.track_end)
    candidates = ()
    if internal:
        classification = "gap_boundary"
    elif at_video:
        classification = "video_censored"
    elif window_limited:
        classification = "window_censored"
    elif neighbor is None:
        classification = "insufficient_evidence"
    else:
        # For both endpoints the adjacent in-fragment point must lie farther
        # inside relative to that same edge. At the end this means the observed
        # movement was outward; at the start it means inward.
        neighbor_distances = _edge_distances(neighbor, scope)
        candidates = tuple(edge for edge in edges
                           if neighbor_distances[edge] > distances[edge] and
                           neighbor_distances[edge] - distances[edge] >= policy.min_normal_displacement_px)
        if candidates:
            classification = "entry_candidate" if start else "exit_candidate"
        else:
            classification = "observed_start" if start else "observed_end"
    return EndpointEvidence("start" if start else "end", point, classification,
                            edges, candidates, at_track, at_video, window_limited,
                            None if neighbor is None else neighbor.frame_number)


def analyze_endpoints(points: Iterable[TrajectoryPointData], *, scope: EndpointScope,
                      policy: EndpointPolicy = EndpointPolicy(), first_frame=0,
                      last_frame=None) -> EndpointAnalysis:
    """Extract observed fragments and weak image-edge candidates, not crossings.

    All gaps >1 frame split a fragment, regardless of the separate motion
    calculation policy. No data are extrapolated into unobserved frames.
    """
    if not isinstance(scope, EndpointScope):
        raise TypeError("Expected EndpointScope.")
    if not isinstance(policy, EndpointPolicy):
        raise TypeError("Expected EndpointPolicy.")
    _integer(first_frame, "first frame")
    if last_frame is not None:
        _integer(last_frame, "last frame", first_frame)
    groups = []
    gaps = []
    previous = None
    count = 0
    for point in points:
        if not isinstance(point, TrajectoryPointData):
            raise TypeError("Expected TrajectoryPointData.")
        point.validate_in_video(fps=scope.fps, width=scope.width, height=scope.height,
                                duration=scope.duration, track_start=scope.track_start,
                                track_end=scope.track_end)
        if point.frame_number < first_frame or (last_frame is not None and point.frame_number > last_frame):
            raise ValueError("Point outside requested analysis window.")
        if previous is not None:
            frames = point.frame_number - previous.frame_number
            if frames <= 0 or point.timestamp <= previous.timestamp:
                raise ValueError("Points must have strictly increasing frames and timestamps.")
            if frames > 1:
                gaps.append(ObservationGap(previous.frame_number, point.frame_number,
                                           previous.timestamp, point.timestamp, frames - 1,
                                           point.timestamp - previous.timestamp))
                groups.append([])
        else:
            groups.append([])
        groups[-1].append(point)
        count += 1
        previous = point
    fragments = []
    for i, group in enumerate(groups):
        # Only the outer endpoints can be candidates. Internal endpoints
        # represent loss/resumption of observation, not physical transitions.
        first = _endpoint(group[0], group[1] if len(group) > 1 else None,
                          start=True, internal=i>0, scope=scope, policy=policy,
                          window_limited=i==0 and first_frame>0)
        last = _endpoint(group[-1], group[-2] if len(group) > 1 else None,
                         start=False, internal=i<len(groups)-1, scope=scope, policy=policy,
                         window_limited=i==len(groups)-1 and last_frame is not None)
        fragments.append(ObservedFragment(len(group), first, last,
                                          group[-1].timestamp-group[0].timestamp))
    return EndpointAnalysis(scope, policy, first_frame, last_frame, count,
                            fragments[0].first if fragments else None,
                            fragments[-1].last if fragments else None,
                            tuple(fragments), tuple(gaps))
