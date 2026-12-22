"""Bounded, deterministic proposals for local trajectory-fragment review.

All inputs and outputs are immutable evidence. No appearance score, identity
assignment or track/database mutation occurs in this module.
"""
from bisect import bisect_right
from dataclasses import dataclass
from hashlib import sha256
import json
from math import isfinite
from typing import Iterable

from src.tracking.models import ObservationSource, TrackingResult
from .candidates import ContinuityProposal, TrackEndpoint, propose_continuity
from .gallery import TrackKey

CONTINUITY_CANDIDATE_PROTOCOL = 'ubaas-local-continuity-v1'


def _positive(value, name):
    if isinstance(value, bool) or not isinstance(value, (float, int)):
        raise ValueError(f'{name} must be positive and finite')
    try:
        value = float(value)
    except OverflowError as exc:
        raise ValueError(f'{name} must be positive and finite') from exc
    if not isfinite(value) or value <= 0:
        raise ValueError(f'{name} must be positive and finite')
    return value


def _limit(value, name):
    if type(value) is not int or value < 1:
        raise ValueError(f'{name} must be a positive integer')
    return value


@dataclass(frozen=True)
class TrackSpan:
    """First and last direct detection-associated observations of one track."""
    first: TrackEndpoint
    last: TrackEndpoint

    def __post_init__(self):
        if not isinstance(self.first, TrackEndpoint) or not isinstance(self.last, TrackEndpoint):
            raise ValueError('Expected track endpoints')
        if self.first.key != self.last.key:
            raise ValueError('Endpoints must belong to the same track')
        if self.first.frame_index == self.last.frame_index:
            if self.first != self.last:
                raise ValueError('One-frame spans must use identical endpoints')
        elif (self.first.frame_index > self.last.frame_index
              or self.first.timestamp >= self.last.timestamp):
            raise ValueError('Span endpoints must be chronological')

    @property
    def key(self) -> TrackKey:
        return self.first.key


@dataclass(frozen=True)
class CandidatePolicy:
    """Explicit, camera-specific limits; none is a calibrated identity threshold."""
    max_gap_seconds: float
    max_distance_pixels: float
    max_input_spans: int = 10000
    max_pair_checks: int = 100000
    max_candidates: int = 1000

    def __post_init__(self):
        for name in ('max_gap_seconds', 'max_distance_pixels'):
            object.__setattr__(self, name, _positive(getattr(self, name), name))
        for name in ('max_input_spans', 'max_pair_checks', 'max_candidates'):
            _limit(getattr(self, name), name)


@dataclass(frozen=True)
class RankedContinuityProposal:
    candidate_id: str
    rank: int
    proposal: ContinuityProposal


@dataclass(frozen=True)
class CandidateBatch:
    policy: CandidatePolicy
    candidates: tuple[RankedContinuityProposal, ...]
    input_count: int
    unique_track_count: int
    pair_checks: int
    eligible_count: int
    protocol: str = CONTINUITY_CANDIDATE_PROTOCOL

    @property
    def duplicate_span_count(self):
        return self.input_count - self.unique_track_count

    @property
    def rejected_pair_count(self):
        """Rejected among pairs examined within the positive time window."""
        return self.pair_checks - self.eligible_count

    @property
    def omitted_candidate_count(self):
        """Eligible proposals not returned due to the explicit output cap."""
        return self.eligible_count - len(self.candidates)


def collect_track_spans(video_id: int, frames: Iterable[TrackingResult], *,
                        max_tracks: int = 10000) -> tuple[TrackSpan, ...]:
    """Collect first/last detector-associated person boxes in a complete slice.

    The caller is responsible for providing a single fixed-camera video slice,
    a consistent tracker execution, and all relevant frames. Coordinates are
    bottom-centres of track boxes, not calibrated ground positions. Predicted
    and unobserved states contribute no endpoint evidence. No pixels are read.
    """
    if type(video_id) is not int or video_id < 1:
        raise ValueError('Invalid video ID')
    _limit(max_tracks, 'max_tracks')
    spans = {}
    scope = previous = None
    for frame in frames:
        if not isinstance(frame, TrackingResult):
            raise ValueError('Expected TrackingResult')
        current_scope = (frame.tracking_session_id, frame.tracker_name,
                         frame.detection_model_name, frame.frame_width, frame.frame_height)
        if scope is None:
            scope = current_scope
        elif current_scope != scope:
            raise ValueError('Tracking session, model or frame geometry changed')
        if previous is not None and (frame.frame_index <= previous[0]
                                     or frame.timestamp <= previous[1]):
            raise ValueError('Tracking frames must be strictly chronological')
        previous = frame.frame_index, frame.timestamp
        for obs in frame.observations:
            if (obs.source != ObservationSource.DETECTION
                    or obs.class_name.casefold() != 'person'):
                continue
            key = TrackKey(video_id, frame.tracking_session_id, obs.tracker_id)
            x, y = obs.bottom_center
            endpoint = TrackEndpoint(key, frame.frame_index, frame.timestamp, x, y)
            if key not in spans:
                if len(spans) >= max_tracks:
                    raise ValueError('Track span limit exceeded')
                spans[key] = TrackSpan(endpoint, endpoint)
            else:
                spans[key] = TrackSpan(spans[key].first, endpoint)
    return tuple(sorted(spans.values(), key=lambda s: s.key.tracker_id))


def _candidate_id(proposal):
    def evidence(endpoint):
        key = endpoint.key
        return [key.video_id, key.tracking_session_id, key.tracker_id,
                endpoint.frame_index, endpoint.timestamp.as_integer_ratio(),
                endpoint.x.as_integer_ratio(), endpoint.y.as_integer_ratio()]
    payload = [CONTINUITY_CANDIDATE_PROTOCOL, evidence(proposal.previous),
               evidence(proposal.following)]
    return sha256(json.dumps(payload, ensure_ascii=True, separators=(',', ':'),
                             allow_nan=False).encode('ascii')).hexdigest()


def generate_continuity_candidates(spans: Iterable[TrackSpan],
                                   policy: CandidatePolicy) -> CandidateBatch:
    """Return ranked pending proposals from one video/session.

    Sort by gap, then pixel distance, then source and destination tracker IDs.
    The order is a review heuristic, not a probability or assignment. Exact
    duplicate spans are collapsed; conflicting repeats and mixed scopes fail
    closed. The pair budget raises instead of returning an incomplete scan.
    """
    if not isinstance(policy, CandidatePolicy):
        raise ValueError('Expected CandidatePolicy')
    unique = {}
    scope = None
    input_count = 0
    for span in spans:
        input_count += 1
        if input_count > policy.max_input_spans:
            raise ValueError('Input span limit exceeded')
        if not isinstance(span, TrackSpan):
            raise ValueError('Expected TrackSpan')
        current = span.key.video_id, span.key.tracking_session_id
        if scope is None:
            scope = current
        elif scope != current:
            raise ValueError('Batch must contain one video and tracking session')
        if span.key in unique and unique[span.key] != span:
            raise ValueError('Conflicting spans for one track')
        unique[span.key] = span

    starts = sorted(unique.values(), key=lambda s: (s.first.timestamp, s.key.tracker_id))
    start_times = [s.first.timestamp for s in starts]
    eligible = []
    checks = 0
    for source in starts:
        index = bisect_right(start_times, source.last.timestamp)
        while index < len(starts):
            target = starts[index]
            if target.first.timestamp - source.last.timestamp > policy.max_gap_seconds:
                break
            checks += 1
            if checks > policy.max_pair_checks:
                raise ValueError('Candidate pair budget exceeded; no partial batch returned')
            proposal = propose_continuity(
                source.last, target.first,
                max_gap_seconds=policy.max_gap_seconds,
                max_distance_pixels=policy.max_distance_pixels,
            )
            if proposal is not None:
                eligible.append(proposal)
            index += 1

    eligible.sort(key=lambda p: (p.gap_seconds, p.distance_pixels,
                                 p.previous.key.tracker_id, p.following.key.tracker_id))
    retained = tuple(RankedContinuityProposal(_candidate_id(p), rank, p)
                     for rank, p in enumerate(eligible[:policy.max_candidates], 1))
    return CandidateBatch(policy, retained, input_count, len(unique), checks, len(eligible))
