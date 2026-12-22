"""Video/project-scoped researcher-owned Track lifecycle (Phase 10.2)."""
from dataclasses import dataclass
from datetime import datetime, timezone
import math
import re
from typing import Callable

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.database.models import BehaviouralEvent, Track, Video
from src.database.repositories.track_repository import TrackRepository
from src.services.exceptions import EntityNotFoundError, ValidationError


class DuplicateTrackCodeError(ValidationError):
    """A video already reserves this current Track code."""


class TrackRevisionConflict(ValidationError):
    """Stale research Track snapshot."""


class TrackStateError(ValidationError):
    """Invalid lifecycle transition."""


class TrackIntervalConflict(ValidationError):
    """Proposed interval would exclude an existing linked event."""


@dataclass(frozen=True)
class TrackSnapshot:
    track_id: int
    project_id: int
    video_id: int
    subject_id: int | None
    track_code: str
    start_time: float
    end_time: float
    tracker_name: str | None
    is_manual: bool
    is_active: bool
    revision: int
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None
    archive_reason: str | None


_ID_MAX = 2**31 - 1
_REVISION_MAX = 2**63 - 1
MAX_PAGE = 1000
_CODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,49}")


def _integer(value, name, *, minimum=1, maximum=_ID_MAX):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValidationError(f"Invalid {name}.")
    return value


def _code(value):
    if not isinstance(value, str) or not _CODE.fullmatch(value.strip()):
        raise ValidationError("Track code must be 1–50 ASCII letters/digits with optional . _ -.")
    return value.strip()


def _seconds(value, field):
    if type(value) not in (int, float):
        raise ValidationError(f"{field} must be finite nonnegative seconds.")
    try:
        value = float(value)
    except (OverflowError, ValueError) as exc:
        raise ValidationError(f"{field} must be finite nonnegative seconds.") from exc
    if not math.isfinite(value) or value < 0:
        raise ValidationError(f"{field} must be finite nonnegative seconds.")
    return value


def _interval(start, end, duration):
    start = _seconds(start, "Start time")
    end = _seconds(end, "End time")
    duration = _seconds(duration, "Known video duration")
    if end < start or end > duration:
        raise ValidationError("Track interval must satisfy 0 <= start <= end <= video duration.")
    return start, end


def _reason(value):
    if not isinstance(value, str):
        raise ValidationError("Archive reason required.")
    value = value.strip()
    if (not value or len(value) > 500 or "\x00" in value
            or any(0xD800 <= ord(c) <= 0xDFFF for c in value)):
        raise ValidationError("Archive reason must be 1–500 characters.")
    return value


def _video(session, project_id, video_id):
    _integer(project_id, "project ID")
    _integer(video_id, "video ID")
    row = session.scalar(select(Video).where(Video.project_id == project_id, Video.id == video_id))
    if row is None:
        raise EntityNotFoundError("Video not found in this project.")
    return row


def _snapshot(track, project_id):
    return TrackSnapshot(
        track.id, project_id, track.video_id, track.subject_id, track.track_code,
        track.start_time, track.end_time, track.tracker_name, track.is_manual,
        track.is_active, track.revision, track.created_at, track.updated_at,
        track.archived_at, track.archive_reason,
    )


def _translate_integrity(exc):
    name = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
    if name == "uq_track_video_code":
        raise DuplicateTrackCodeError("Track code already reserved in this video.") from exc
    if name == "tracks_video_id_fkey":
        raise EntityNotFoundError("Video not found in this project.") from exc
    raise exc


class TrackService:
    """Research Tracks, not algorithm tracker proposals or identity assignment.

    Fresh transaction per operation; immutable snapshots; no hard delete.
    New research Tracks are manual, initially unassigned and not linked to
    any detection/tracking run. Legacy source metadata remains read-only.
    """
    def __init__(self, session_factory: Callable[[], Session]):
        if not callable(session_factory):
            raise TypeError("session_factory must create a fresh Session")
        self._session_factory = session_factory

    def create(self, project_id: int, video_id: int, track_code: str,
               start_time: float, end_time: float) -> TrackSnapshot:
        track_code = _code(track_code)
        try:
            with self._session_factory() as session, session.begin():
                video = _video(session, project_id, video_id)
                start, end = _interval(start_time, end_time, video.duration)
                track = TrackRepository(session).create(
                    video_id, track_code, start, end, is_manual=True)
                return _snapshot(track, project_id)
        except IntegrityError as exc:
            _translate_integrity(exc)

    def get(self, project_id: int, video_id: int, track_id: int) -> TrackSnapshot:
        _integer(track_id, "track ID")
        with self._session_factory() as session, session.begin():
            _video(session, project_id, video_id)
            row = TrackRepository(session).get_scoped(video_id, track_id)
            if row is None:
                raise EntityNotFoundError("Track not found in this video.")
            return _snapshot(row, project_id)

    def list_tracks(self, project_id: int, video_id: int, *, status: str = "active",
                    after_id: int = 0, limit: int = 100) -> tuple[TrackSnapshot, ...]:
        _integer(after_id, "after ID", minimum=0)
        _integer(limit, "page limit", maximum=MAX_PAGE)
        if not isinstance(status, str) or status not in ("active", "archived", "all"):
            raise ValidationError("Invalid track status filter.")
        with self._session_factory() as session, session.begin():
            _video(session, project_id, video_id)
            rows = TrackRepository(session).list_page(
                video_id, is_active={"active": True, "archived": False, "all": None}[status],
                after_id=after_id, limit=limit)
            return tuple(_snapshot(row, project_id) for row in rows)

    def _locked(self, session, project_id, video_id, track_id, expected_revision):
        video = _video(session, project_id, video_id)
        _integer(track_id, "track ID")
        _integer(expected_revision, "expected revision", maximum=_REVISION_MAX)
        track = TrackRepository(session).lock_track(track_id, video_id=video_id)
        if track is None:
            raise EntityNotFoundError("Track not found in this video.")
        if track.revision != expected_revision:
            raise TrackRevisionConflict("Track revision changed; reload before editing.")
        return video, track

    @staticmethod
    def _advance(track):
        if track.revision == _REVISION_MAX:
            raise TrackStateError("Track revision limit reached.")
        track.revision += 1

    def update(self, project_id: int, video_id: int, track_id: int, *,
               expected_revision: int, track_code: str | None = None,
               start_time: float | None = None, end_time: float | None = None) -> TrackSnapshot:
        """Update code/time only, without altering source/subject links or events."""
        if track_code is not None:
            track_code = _code(track_code)
        if start_time is not None:
            start_time = _seconds(start_time, "Start time")
        if end_time is not None:
            end_time = _seconds(end_time, "End time")
        try:
            with self._session_factory() as session, session.begin():
                video, track = self._locked(session, project_id, video_id, track_id, expected_revision)
                if not track.is_active:
                    raise TrackStateError("Restore archived track before editing.")
                start = track.start_time if start_time is None else start_time
                end = track.end_time if end_time is None else end_time
                interval_changed = (start, end) != (track.start_time, track.end_time)
                code_changed = track_code is not None and track_code != track.track_code
                if interval_changed:
                    start, end = _interval(start, end, video.duration)
                    # Every existing event, irrespective of validation status,
                    # must remain contained in the new research interval.
                    excluded = session.scalar(select(BehaviouralEvent.id).where(
                        BehaviouralEvent.track_id == track.id,
                        or_(BehaviouralEvent.start_time < start, BehaviouralEvent.end_time > end),
                    ).limit(1))
                    if excluded is not None:
                        raise TrackIntervalConflict("Track interval would exclude a linked event.")
                    track.start_time, track.end_time = start, end
                if code_changed:
                    track.track_code = track_code
                if interval_changed or code_changed:
                    self._advance(track)
                    session.flush()
                return _snapshot(track, project_id)
        except IntegrityError as exc:
            _translate_integrity(exc)

    def archive(self, project_id: int, video_id: int, track_id: int, *,
                expected_revision: int, reason: str) -> TrackSnapshot:
        reason = _reason(reason)
        with self._session_factory() as session, session.begin():
            _, track = self._locked(session, project_id, video_id, track_id, expected_revision)
            if not track.is_active:
                raise TrackStateError("Track is already archived.")
            self._advance(track)
            track.is_active = False
            track.archived_at = datetime.now(timezone.utc)
            track.archive_reason = reason
            session.flush()
            return _snapshot(track, project_id)

    def restore(self, project_id: int, video_id: int, track_id: int, *,
                expected_revision: int) -> TrackSnapshot:
        with self._session_factory() as session, session.begin():
            _, track = self._locked(session, project_id, video_id, track_id, expected_revision)
            if track.is_active:
                raise TrackStateError("Track is already active.")
            self._advance(track)
            track.is_active = True
            track.archived_at = None
            track.archive_reason = None
            session.flush()
            return _snapshot(track, project_id)
