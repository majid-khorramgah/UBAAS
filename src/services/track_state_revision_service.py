"""Track-scoped LIFO compensation of interval decisions, not raw observations."""
from sqlalchemy import select
from src.database.track_state_models import ResearchTrackState, TrackStateRevision
from src.services.track_state_service import TrackStateService, validate_state
from src.services.bounding_box_service import BoundingBoxService
from src.services.track_service import TrackService, TrackRevisionConflict, _integer, _REVISION_MAX
from src.services.track_edit_service import _approval
from src.services.exceptions import ValidationError
from dataclasses import dataclass


def replay_states(decisions, compensations):
    undo, redo = [], []
    events = [(r.track_revision, False, r) for r in decisions]
    events += [(r.track_revision, True, r) for r in compensations]
    previous = 0
    for revision, compensation, row in sorted(events, key=lambda e: e[0]):
        if revision <= previous:
            raise ValidationError('Duplicate or invalid state revision.')
        previous = revision
        if not compensation:
            undo.append(row.id)
            redo.clear()
        elif row.operation == 'undo' and undo and undo[-1] == row.target_id:
            redo.append(undo.pop())
        elif row.operation == 'redo' and redo and redo[-1] == row.target_id:
            undo.append(redo.pop())
        else:
            raise ValidationError('Invalid state compensation history.')
    return undo, redo


def load_history(session, track_id):
    decisions = list(session.scalars(select(ResearchTrackState).where(ResearchTrackState.track_id == track_id)))
    compensations = list(session.scalars(select(TrackStateRevision).where(TrackStateRevision.track_id == track_id)))
    return decisions, compensations


@dataclass(frozen=True)
class StateRevisionSnapshot:
    id: int
    track_id: int
    track_revision: int
    target_id: int
    operation: str
    reviewer_id: str
    reason: str


def snapshot(row):
    return StateRevisionSnapshot(**{k: getattr(row, k) for k in StateRevisionSnapshot.__dataclass_fields__})


class TrackStateRevisionService(TrackStateService):
    def apply(self, project_id, video_id, track_id, *, operation, expected_revision, confirmed, reviewer_id, reason):
        actor, reason = _approval(confirmed, reviewer_id, reason)
        _integer(expected_revision, 'track revision', maximum=_REVISION_MAX)
        if operation not in ('undo', 'redo'):
            raise ValidationError('Expected undo or redo.')
        with self._session_factory() as session, session.begin():
            video, track = BoundingBoxService._track(session, project_id, video_id, track_id, True)
            if track.revision != expected_revision:
                raise TrackRevisionConflict('Track revision changed; reload before editing.')
            decisions, compensations = load_history(session, track_id)
            undo, redo = replay_states(decisions, compensations)
            stack = undo if operation == 'undo' else redo
            if not stack:
                raise ValidationError('No state decision available for ' + operation)
            target = next(r for r in decisions if r.id == stack[-1])
            validate_state(track, video, target.dimension, target.state, target.start_time, target.end_time)
            TrackService._advance(track)
            row = TrackStateRevision(track_id=track_id, track_revision=track.revision,
                target_id=target.id, operation=operation, reviewer_id=actor, reason=reason)
            session.add(row)
            session.flush()
            return snapshot(row)

    def compensation_history(self, project_id, video_id, track_id, *, after_revision=0, limit=100):
        _integer(after_revision, 'after revision', minimum=0, maximum=_REVISION_MAX)
        _integer(limit, 'limit', maximum=1000)
        with self._session_factory() as session, session.begin():
            BoundingBoxService._track(session, project_id, video_id, track_id)
            return tuple(snapshot(r) for r in session.scalars(select(TrackStateRevision).where(
                TrackStateRevision.track_id == track_id, TrackStateRevision.track_revision > after_revision
            ).order_by(TrackStateRevision.track_revision).limit(limit)))
