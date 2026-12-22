"""Explicit, independent visibility and continuity decisions; no inferred geometry."""
from dataclasses import dataclass
from sqlalchemy import select
from src.database.models import ResearchTrackState
from src.services.bounding_box_service import BoundingBoxService
from src.services.track_service import TrackService, _integer, _seconds, _REVISION_MAX, TrackRevisionConflict
from src.services.track_edit_service import _approval
from src.services.exceptions import ValidationError

STATES = {'visibility': ('visible','partially_occluded','fully_occluded','lost','unknown'),
          'identity': ('uncertain','confirmed','unknown')}


def validate_state(track, video, dimension, state, start_time, end_time):
    if not isinstance(dimension, str) or dimension not in STATES or state not in STATES[dimension]:
        raise ValidationError('Invalid state dimension or value.')
    start, end = _seconds(start_time, 'start time'), _seconds(end_time, 'end time')
    duration = _seconds(video.duration, 'video duration')
    if not track.start_time <= start <= end <= min(track.end_time, duration):
        raise ValidationError('State interval outside Track or video.')
    return start, end


@dataclass(frozen=True)
class TrackStateSnapshot:
    id: int
    track_id: int
    track_revision: int
    dimension: str
    state: str
    start_time: float
    end_time: float
    reviewer_id: str
    reason: str


def _snapshot(row):
    return TrackStateSnapshot(**{k: getattr(row,k) for k in TrackStateSnapshot.__dataclass_fields__})


class TrackStateService:
    def __init__(self, session_factory):
        self._session_factory = session_factory

    def record(self, project_id, video_id, track_id, *, dimension, state, start_time, end_time,
               expected_revision, confirmed, reviewer_id, reason):
        actor, reason = _approval(confirmed, reviewer_id, reason)
        _integer(expected_revision, 'track revision', maximum=_REVISION_MAX)
        with self._session_factory() as session, session.begin():
            video, track = BoundingBoxService._track(session, project_id, video_id, track_id, True)
            if track.revision != expected_revision:
                raise TrackRevisionConflict('Track revision changed; reload before editing.')
            start, end = validate_state(track, video, dimension, state, start_time, end_time)
            TrackService._advance(track)
            row = ResearchTrackState(track_id=track_id, track_revision=track.revision,
                dimension=dimension, state=state, start_time=start, end_time=end,
                reviewer_id=actor, reason=reason)
            session.add(row)
            session.flush()
            return _snapshot(row)

    def at_time(self, project_id, video_id, track_id, timestamp):
        timestamp = _seconds(timestamp, 'timestamp')
        with self._session_factory() as session, session.begin():
            video, track = BoundingBoxService._track(session, project_id, video_id, track_id)
            validate_state(track, video, 'visibility', 'unknown', timestamp, timestamp)
            from src.services.track_state_revision_service import load_history, replay_states
            decisions, compensations = load_history(session, track_id)
            active, _ = replay_states(decisions, compensations)
            active = set(active)
            result = {}
            for dimension in STATES:
                row = max((r for r in decisions if r.id in active and r.dimension == dimension
                           and r.start_time <= timestamp <= r.end_time),
                          key=lambda r: r.track_revision, default=None)
                result[dimension] = _snapshot(row) if row is not None else None
            return result

    def history(self, project_id, video_id, track_id, *, after_revision=0, limit=100):
        _integer(after_revision, 'after revision', minimum=0, maximum=_REVISION_MAX)
        _integer(limit, 'limit', maximum=1000)
        with self._session_factory() as session, session.begin():
            BoundingBoxService._track(session, project_id, video_id, track_id)
            return tuple(_snapshot(row) for row in session.scalars(select(ResearchTrackState).where(
                ResearchTrackState.track_id == track_id, ResearchTrackState.track_revision > after_revision
            ).order_by(ResearchTrackState.track_revision).limit(limit)))
