"""Researcher-approved, Track-scoped assignment undo/redo.

Only reversible assignment decisions participate. Raw tracking observations,
Re-ID proposals and behavioural events are never changed by this service.
"""
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select

from src.database.track_assignment_models import TrackAssignmentDecision, TrackAssignmentRevision
from src.database.repositories.track_repository import TrackRepository
from src.database.repositories.subject_repository import SubjectRepository
from src.services.exceptions import EntityNotFoundError, ValidationError
from src.services.track_edit_service import _approval
from src.services.track_service import (
    TrackService, TrackStateError, TrackAssignmentConflict, _integer, _video, _REVISION_MAX,
)


@dataclass(frozen=True)
class AssignmentStack:
    subject_id: int | None
    undo: tuple[int, ...]
    redo: tuple[int, ...]


def replay_assignments(decisions, compensations, *, track_id, track_revision, subject_id):
    """Replay the two append-only streams; fail closed on inconsistent history.

    Revision gaps are expected because other Track edits share the token.
    The initial subject comes from the earliest real decision, not an
    assumed unassigned state (legacy/result Tracks may already be assigned).
    """
    _integer(track_id, "track ID")
    _integer(track_revision, "track revision", maximum=_REVISION_MAX)
    if subject_id is not None:
        _integer(subject_id, "subject ID")
    events = [(r.track_revision, False, r) for r in decisions]
    events += [(r.track_revision, True, r) for r in compensations]
    for rev, _, row in events:
        _integer(rev, "assignment history revision", minimum=2, maximum=track_revision)
        if row.track_id != track_id:
            raise ValidationError("Assignment history contains a different Track.")
        for value in (row.previous_subject_id, row.new_subject_id):
            if value is not None:
                _integer(value, "historical subject ID")
        if row.previous_subject_id == row.new_subject_id:
            raise ValidationError("Invalid assignment history transition.")
    if not events:
        return AssignmentStack(subject_id, (), ())
    undo, redo, originals, seen_compensations = [], [], {}, set()
    previous_revision = 1
    current = None
    for rev, compensation, row in sorted(events, key=lambda e: e[0]):
        if rev <= previous_revision:
            raise ValidationError("Duplicate or invalid assignment history revision.")
        if previous_revision == 1:
            if compensation:
                raise ValidationError("Assignment compensation precedes the original decision.")
            current = row.previous_subject_id
        previous_revision = rev
        _integer(row.id, "assignment history row ID", maximum=_REVISION_MAX)
        if row.previous_subject_id != current:
            raise ValidationError("Discontinuous assignment history.")
        if not compensation:
            expected = ("assign" if current is None else
                        "detach" if row.new_subject_id is None else "reassign")
            if row.operation != expected or row.id in originals:
                raise ValidationError("Invalid original assignment decision.")
            originals[row.id] = row
            undo.append(row.id)
            redo.clear()
        else:
            _integer(row.target_id, "assignment target ID", maximum=_REVISION_MAX)
            if row.id in seen_compensations:
                raise ValidationError("Duplicate assignment compensation ID.")
            seen_compensations.add(row.id)
            if row.operation == "undo":
                source, destination = undo, redo
            elif row.operation == "redo":
                source, destination = redo, undo
            else:
                raise ValidationError("Invalid assignment compensation operation.")
            if not source or source[-1] != row.target_id:
                raise ValidationError("Assignment compensation is not at the top of its stack.")
            target = originals[row.target_id]
            expected_subject = (target.previous_subject_id if row.operation == "undo"
                                else target.new_subject_id)
            expected_previous = (target.new_subject_id if row.operation == "undo"
                                 else target.previous_subject_id)
            if row.new_subject_id != expected_subject or current != expected_previous:
                raise ValidationError("Assignment compensation does not reverse or repeat its target.")
            destination.append(source.pop())
        current = row.new_subject_id
    if current != subject_id:
        raise ValidationError("Live Track assignment disagrees with its approval history.")
    return AssignmentStack(current, tuple(undo), tuple(redo))


def load_assignment_history(session, track_id):
    decisions = list(session.scalars(select(TrackAssignmentDecision).where(
        TrackAssignmentDecision.track_id == track_id)))
    compensations = list(session.scalars(select(TrackAssignmentRevision).where(
        TrackAssignmentRevision.track_id == track_id)))
    return decisions, compensations


def validated_assignment_history(session, track):
    decisions, compensations = load_assignment_history(session, track.id)
    stack = replay_assignments(decisions, compensations, track_id=track.id,
                               track_revision=track.revision, subject_id=track.subject_id)
    return decisions, stack


@dataclass(frozen=True)
class AssignmentRevisionSnapshot:
    id: int
    project_id: int
    video_id: int
    track_id: int
    track_revision: int
    target_id: int
    operation: str
    previous_subject_id: int | None
    new_subject_id: int | None
    reviewer_id: str
    reason: str
    created_at: datetime


@dataclass(frozen=True)
class AssignmentStackSnapshot:
    track_revision: int
    subject_id: int | None
    undo_target_id: int | None
    redo_target_id: int | None
    editable: bool


def _snapshot(row, project_id, video_id):
    return AssignmentRevisionSnapshot(
        row.id, project_id, video_id, row.track_id, row.track_revision, row.target_id,
        row.operation, row.previous_subject_id, row.new_subject_id, row.reviewer_id,
        row.reason, row.created_at,
    )


class TrackAssignmentRevisionService(TrackService):
    """Independent assignment stack for each Track, using the shared revision token."""

    def apply(self, project_id, video_id, track_id, *, operation, expected_revision,
              confirmed, reviewer_id, reason):
        actor, reason = _approval(confirmed, reviewer_id, reason)
        if operation not in ("undo", "redo"):
            raise ValidationError("Expected undo or redo.")
        with self._session_factory() as session, session.begin():
            _, track = self._locked(session, project_id, video_id, track_id, expected_revision)
            repo = TrackRepository(session)
            if not track.is_active or repo.is_consumed(track.id):
                raise TrackStateError("Archived or consumed Track cannot change assignment.")
            decisions, stack = validated_assignment_history(session, track)
            available = stack.undo if operation == "undo" else stack.redo
            if not available:
                raise TrackAssignmentConflict("No assignment decision available for " + operation + ".")
            target = next(row for row in decisions if row.id == available[-1])
            new_id = target.previous_subject_id if operation == "undo" else target.new_subject_id
            if new_id is not None:
                subject = SubjectRepository(session).lock_subject(new_id, project_id=project_id)
                if subject is None:
                    raise EntityNotFoundError("Subject not found in this project.")
                if not subject.is_active:
                    raise TrackAssignmentConflict("Cannot assign to an archived subject.")
                if repo.has_conflicting_events(track, project_id, new_id):
                    raise TrackAssignmentConflict("Assignment conflicts with an existing linked event.")
            previous = track.subject_id
            self._advance(track)
            track.subject_id = new_id
            row = TrackAssignmentRevision(
                track_id=track.id, track_revision=track.revision, target_id=target.id,
                operation=operation, previous_subject_id=previous, new_subject_id=new_id,
                reviewer_id=actor, reason=reason,
            )
            session.add(row)
            session.flush()
            return _snapshot(row, project_id, video_id)

    def stack_status(self, project_id, video_id, track_id):
        """Candidates, not authorization: apply() rechecks live evidence and revision."""
        _integer(track_id, "track ID")
        with self._session_factory() as session, session.begin():
            _video(session, project_id, video_id)
            repo = TrackRepository(session)
            track = repo.lock_track(track_id, video_id=video_id)
            if track is None:
                raise EntityNotFoundError("Track not found in this video.")
            _, stack = validated_assignment_history(session, track)
            return AssignmentStackSnapshot(
                track.revision, track.subject_id,
                stack.undo[-1] if stack.undo else None, stack.redo[-1] if stack.redo else None,
                track.is_active and not repo.is_consumed(track.id),
            )

    def compensation_history(self, project_id, video_id, track_id, *, after_revision=0, limit=100):
        """Immutable, revision-ordered compensation records, including archived Tracks."""
        _integer(track_id, "track ID")
        _integer(after_revision, "after revision", minimum=0, maximum=_REVISION_MAX)
        _integer(limit, "page limit", maximum=1000)
        with self._session_factory() as session, session.begin():
            _video(session, project_id, video_id)
            if TrackRepository(session).get_scoped(video_id, track_id) is None:
                raise EntityNotFoundError("Track not found in this video.")
            rows = session.scalars(select(TrackAssignmentRevision).where(
                TrackAssignmentRevision.track_id == track_id,
                TrackAssignmentRevision.track_revision > after_revision
            ).order_by(TrackAssignmentRevision.track_revision).limit(limit))
            return tuple(_snapshot(row, project_id, video_id) for row in rows)
