"""Conservative per-Track lifecycle undo/redo; no physical Track deletion."""
from dataclasses import dataclass
from datetime import datetime, timezone
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from src.database.models import BehaviouralEvent, ResearchBoundingBox, ResearchTrackState, Trajectory
from src.database.repositories.trajectory_repository import TrajectoryRepository
from src.database.track_revision_models import TrackLifecycleRevision
from src.database.repositories.track_repository import TrackRepository
from src.services.track_service import (TrackService, TrackStateError, TrackRevisionConflict,
    _integer, _interval, _video, _snapshot, _translate_integrity, _REVISION_MAX)
from src.services.track_edit_service import _approval
from src.services.exceptions import ValidationError, EntityNotFoundError


def state(track):
    return dict(code=track.track_code, start=track.start_time, end=track.end_time,
                active=track.is_active, archived_at=track.archived_at.astimezone(timezone.utc).isoformat() if track.archived_at else None,
                archive_reason=track.archive_reason, subject_id=track.subject_id)


def record_lifecycle(session, track, operation, before, reason):
    session.add(TrackLifecycleRevision(track_id=track.id, track_revision=track.revision,
        operation=operation, before=before, after=state(track), reason=reason))


def load_rows(session, tid):
    return list(session.scalars(select(TrackLifecycleRevision).where(
        TrackLifecycleRevision.track_id == tid).order_by(TrackLifecycleRevision.track_revision)))


def replay(rows):
    """Revision gaps delimit branches; unrelated edits are never silently reversed."""
    undo, redo, last = [], [], None
    for row in rows:
        if last is not None and row.track_revision <= last.track_revision:
            raise ValidationError("Invalid lifecycle revision order.")
        gap = last is not None and row.track_revision != last.track_revision + 1
        if gap:
            undo.clear()
            redo.clear()
        if row.operation in ("create", "update", "archive", "restore"):
            if row.target_id is not None or (row.before is None) != (row.operation == "create"):
                raise ValidationError("Invalid lifecycle original.")
            if last is not None and not gap and row.before != last.after:
                raise ValidationError("Discontinuous lifecycle history.")
            undo.append(row)
            redo.clear()
        elif row.operation in ("undo", "redo"):
            source, dest = (undo, redo) if row.operation == "undo" else (redo, undo)
            if not source or source[-1].id != row.target_id or last is None or row.before != last.after:
                raise ValidationError("Invalid lifecycle compensation.")
            target = source.pop()
            expected = target.after if row.operation == "redo" else target.before
            if expected is None:  # undo create: archived tombstone, not fictional prior row
                expected = dict(target.after, active=False, archived_at=row.after["archived_at"],
                                archive_reason=row.after["archive_reason"])
            if row.after != expected:
                raise ValidationError("Invalid lifecycle compensation state.")
            dest.append(target)
        else:
            raise ValidationError("Invalid lifecycle operation.")
        last = row
    return undo, redo


@dataclass(frozen=True)
class LifecycleRevisionSnapshot:
    id: int
    track_id: int
    track_revision: int
    operation: str
    target_id: int | None
    before: dict | None
    after: dict
    reviewer_id: str | None
    reason: str
    created_at: datetime


def snapshot(row):
    return LifecycleRevisionSnapshot(**{k: getattr(row, k) for k in LifecycleRevisionSnapshot.__dataclass_fields__})


def evidence_exists(session, tid):
    return any(session.scalar(select(model.id).where(model.track_id == tid).limit(1)) is not None
               for model in (BehaviouralEvent, ResearchBoundingBox, ResearchTrackState, Trajectory))


def validate_interval(session, track, video, desired):
    start, end = _interval(desired["start"], desired["end"], video.duration)
    if TrajectoryRepository(session).excludes_points(track.id, start, end):
        raise TrackStateError("Restored interval would exclude trajectory points.")
    for model, low, high in ((BehaviouralEvent, BehaviouralEvent.start_time, BehaviouralEvent.end_time),
                              (ResearchBoundingBox, ResearchBoundingBox.timestamp, ResearchBoundingBox.timestamp),
                              (ResearchTrackState, ResearchTrackState.start_time, ResearchTrackState.end_time)):
        if session.scalar(select(model.id).where(model.track_id == track.id,
                          or_(low < start, high > end)).limit(1)) is not None:
            raise TrackStateError("Restored interval would exclude research evidence.")


class TrackLifecycleRevisionService(TrackService):
    def apply(self, project_id, video_id, track_id, *, operation, expected_revision,
              confirmed, reviewer_id, reason):
        actor, reason = _approval(confirmed, reviewer_id, reason)
        if operation not in ("undo", "redo"):
            raise ValidationError("Expected undo or redo.")
        try:
            with self._session_factory() as session, session.begin():
                video, track = self._locked(session, project_id, video_id, track_id, expected_revision)
                repo = TrackRepository(session)
                if repo.is_consumed(track.id):
                    raise TrackStateError("Topology participant is currently suspended.")
                rows = load_rows(session, track.id)
                undo, redo = replay(rows)
                if not rows or rows[-1].track_revision != track.revision or rows[-1].after != state(track):
                    raise TrackRevisionConflict("Lifecycle history is absent or later edits changed the Track.")
                stack = undo if operation == "undo" else redo
                if not stack:
                    raise TrackStateError("No lifecycle decision available.")
                target = stack[-1]
                before = state(track)
                desired = target.before if operation == "undo" else target.after
                if desired is None:
                    if track.subject_id is not None or repo.has_assignment_history(track.id) or repo.has_edit_history(track.id) or evidence_exists(session, track.id):
                        raise TrackStateError("Cannot undo creation of a Track with research evidence or lineage.")
                    desired = dict(target.after, active=False, archived_at=datetime.now(timezone.utc).isoformat(),
                                   archive_reason=reason)
                if desired["subject_id"] != track.subject_id:
                    raise TrackStateError("Assignment changed; lifecycle cannot change Subject.")
                validate_interval(session, track, video, desired)
                track.track_code = desired["code"]
                track.start_time, track.end_time = desired["start"], desired["end"]
                track.is_active = desired["active"]
                track.archived_at = datetime.fromisoformat(desired["archived_at"]) if desired["archived_at"] else None
                track.archive_reason = desired["archive_reason"]
                self._advance(track)
                row = TrackLifecycleRevision(track_id=track.id, track_revision=track.revision,
                    operation=operation, target_id=target.id, before=before, after=state(track),
                    reviewer_id=actor, reason=reason)
                session.add(row)
                session.flush()
                return snapshot(row)
        except IntegrityError as exc:
            _translate_integrity(exc)

    def history(self, project_id, video_id, track_id, *, after_revision=0, limit=100):
        _integer(track_id, "track ID")
        _integer(after_revision, "after revision", minimum=0, maximum=_REVISION_MAX)
        _integer(limit, "limit", maximum=1000)
        with self._session_factory() as session, session.begin():
            _video(session, project_id, video_id)
            if TrackRepository(session).get_scoped(video_id, track_id) is None:
                raise EntityNotFoundError("Track not found in this video.")
            return tuple(snapshot(row) for row in session.scalars(select(TrackLifecycleRevision).where(
                TrackLifecycleRevision.track_id == track_id,
                TrackLifecycleRevision.track_revision > after_revision
            ).order_by(TrackLifecycleRevision.track_revision).limit(limit)))
