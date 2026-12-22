"""Phase 10.4: explicit, transactional research Track split and approved merge."""
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.database.models import BehaviouralEvent, Subject, Track, TrackEditEventMove, TrackEditOperation
from src.database.repositories.subject_repository import SubjectRepository
from src.database.repositories.track_repository import TrackRepository
from src.services.exceptions import EntityNotFoundError, ValidationError
from src.services.track_service import (
    MAX_PAGE, TrackRevisionConflict, TrackSnapshot, TrackStateError, TrackService,
    _REVISION_MAX, _REVIEWER, _code, _integer, _interval, _seconds,
    _snapshot, _translate_integrity, _video,
)


MAX_EVENT_MOVES = 10_000


class TrackEditConflict(ValidationError):
    """Incompatible source Tracks, edit intervals or historical event evidence."""


@dataclass(frozen=True)
class TrackEditSnapshot:
    operation_id: int
    project_id: int
    video_id: int
    operation: str
    source_track_ids: tuple[int, ...]
    source_archived_revisions: tuple[int, ...]
    result_track_ids: tuple[int, ...]
    result_track_codes: tuple[str, ...]
    subject_id: int | None
    start_time: float
    end_time: float
    split_time: float | None
    merge_gap: float | None
    max_gap_seconds: float | None
    moved_event_count: int
    reviewer_id: str
    reason: str
    created_at: datetime


@dataclass(frozen=True)
class TrackEditEventMoveSnapshot:
    operation_id: int
    event_id: int
    previous_track_id: int
    new_track_id: int


@dataclass(frozen=True)
class TrackEditResult:
    decision: TrackEditSnapshot
    sources: tuple[TrackSnapshot, ...]
    results: tuple[TrackSnapshot, ...]


def _approval(confirmed, reviewer_id, reason):
    if confirmed is not True:
        raise ValidationError("Explicit researcher confirmation is required.")
    if not isinstance(reviewer_id, str) or not _REVIEWER.fullmatch(reviewer_id.strip()):
        raise ValidationError("Reviewer ID must be a 1–80 character ASCII pseudonym.")
    if not isinstance(reason, str):
        raise ValidationError("Edit reason is required.")
    reason = reason.strip()
    if (not reason or len(reason) > 500 or "\x00" in reason
            or any(0xD800 <= ord(c) <= 0xDFFF for c in reason)):
        raise ValidationError("Edit reason must be 1–500 valid characters.")
    return reviewer_id.strip(), reason


def _record(row, project_id):
    return TrackEditSnapshot(
        row.id, project_id, row.video_id, row.operation,
        tuple(x for x in (row.source_first_id, row.source_second_id) if x is not None),
        tuple(x for x in (row.source_first_revision, row.source_second_revision) if x is not None),
        tuple(x for x in (row.result_first_id, row.result_second_id) if x is not None),
        tuple(x for x in (row.result_first_code, row.result_second_code) if x is not None),
        row.subject_id, row.start_time, row.end_time, row.split_time, row.merge_gap,
        row.max_gap_seconds, row.moved_event_count, row.reviewer_id, row.reason, row.created_at,
    )


def _matches_track(track_id):
    return or_(TrackEditOperation.source_first_id == track_id,
               TrackEditOperation.source_second_id == track_id,
               TrackEditOperation.result_first_id == track_id,
               TrackEditOperation.result_second_id == track_id)


class TrackEditService:
    """Consume active research Tracks, create replacements and journal event moves.

    Sources are archived, not deleted. All operations require explicit researcher
    confirmation and revision tokens. Algorithm evidence is never modified.
    """
    def __init__(self, session_factory: Callable[[], Session]):
        if not callable(session_factory):
            raise TypeError("session_factory must create a fresh Session")
        self._session_factory = session_factory

    def _lock_sources(self, session, project_id, video_id, expected):
        video = _video(session, project_id, video_id)
        repo = TrackRepository(session)
        tracks = []
        for tid in sorted(expected):
            row = repo.lock_track(tid, video_id=video_id)
            if row is None:
                raise EntityNotFoundError("Source Track not found in this video.")
            if row.revision != expected[tid]:
                raise TrackRevisionConflict("Source Track revision changed; reload before editing.")
            if not row.is_active or repo.is_consumed(tid):
                raise TrackStateError("Source Track must be active and not previously consumed.")
            if row.revision == _REVISION_MAX:
                raise TrackStateError("Track revision limit reached.")
            _interval(row.start_time, row.end_time, video.duration)
            if row.start_time >= row.end_time:
                raise TrackEditConflict("Source Track must have positive duration.")
            from src.database.models import ResearchBoundingBox
            if session.scalar(select(ResearchBoundingBox.id).where(ResearchBoundingBox.track_id == tid).limit(1)) is not None:
                raise TrackEditConflict("Track has research geometry; explicit geometry transfer is not yet supported.")
            from src.database.models import ResearchTrackState
            if session.scalar(select(ResearchTrackState.id).where(ResearchTrackState.track_id == tid).limit(1)) is not None:
                raise TrackEditConflict("Track has research state history; explicit state transfer is not yet supported.")
            from src.database.repositories.trajectory_repository import TrajectoryRepository
            if TrajectoryRepository(session).exists(tid):
                raise TrackEditConflict("Track has a trajectory; explicit trajectory transfer is not yet supported.")
            tracks.append(row)
        # Lock order is numeric ID; operation semantics use chronological order.
        return sorted(tracks, key=lambda row: (row.start_time, row.id))

    @staticmethod
    def _validate_subject(session, project_id, sources):
        subject_ids = {r.subject_id for r in sources}
        if len(subject_ids) != 1:
            raise TrackEditConflict("Merge requires identical current Subject assignments (including null).")
        subject_id = sources[0].subject_id
        if subject_id is not None:
            subject = SubjectRepository(session).lock_subject(subject_id, project_id=project_id)
            if subject is None or not subject.is_active:
                raise TrackEditConflict("Inherited Subject must be active in the same project.")
        return subject_id

    @staticmethod
    def _events(session, project_id, sources):
        by_id = {t.id: t for t in sources}
        events = list(session.scalars(select(BehaviouralEvent).where(
            BehaviouralEvent.track_id.in_(by_id)
        ).order_by(BehaviouralEvent.id).limit(MAX_EVENT_MOVES + 1)
            .with_for_update().execution_options(populate_existing=True)))
        if len(events) > MAX_EVENT_MOVES:
            raise TrackEditConflict(f"Track edit exceeds the {MAX_EVENT_MOVES} event move limit.")
        subject_ids = {e.subject_id for e in events if e.subject_id is not None}
        if subject_ids:
            matching = set(session.scalars(select(Subject.id).where(
                Subject.project_id == project_id, Subject.id.in_(subject_ids))))
            if matching != subject_ids:
                raise TrackEditConflict("Linked event has an out-of-project Subject.")
        for e in events:
            source = by_id[e.track_id]
            if e.project_id != project_id or e.video_id != source.video_id:
                raise TrackEditConflict("Linked event is outside the source project/video scope.")
            try:
                start = _seconds(e.start_time, "Event start")
                end = _seconds(e.end_time, "Event end")
            except ValidationError as exc:
                raise TrackEditConflict("Linked event has invalid times.") from exc
            if not source.start_time <= start <= end <= source.end_time:
                raise TrackEditConflict("Linked event is outside its original Track interval.")
            if source.subject_id is not None and e.subject_id not in (None, source.subject_id):
                raise TrackEditConflict("Linked event Subject conflicts with its source Track.")
        return events

    @staticmethod
    def _check_group(events):
        if len({e.subject_id for e in events if e.subject_id is not None}) > 1:
            raise TrackEditConflict("Result Track would contain events with contradictory Subject labels.")

    def split_track(self, project_id: int, video_id: int, track_id: int, *,
                    expected_revision: int, split_time: float, left_code: str, right_code: str,
                    confirmed: bool, reviewer_id: str, reason: str) -> TrackEditResult:
        """Partition one positive-duration Track at a strict interior time."""
        tid = _integer(track_id, "track ID")
        revision = _integer(expected_revision, "expected revision", maximum=_REVISION_MAX)
        split = _seconds(split_time, "Split time")
        codes = (_code(left_code), _code(right_code))
        if codes[0] == codes[1]:
            raise TrackEditConflict("Split result codes must be different.")
        actor, reason = _approval(confirmed, reviewer_id, reason)
        try:
            with self._session_factory() as session, session.begin():
                sources = self._lock_sources(session, project_id, video_id, {tid: revision})
                source = sources[0]
                if not source.start_time < split < source.end_time:
                    raise TrackEditConflict("Split time must be strictly inside the source interval.")
                subject_id = self._validate_subject(session, project_id, sources)
                groups = ([], [])
                for event in self._events(session, project_id, sources):
                    # A point event exactly at the split goes to the right.
                    if event.start_time >= split:
                        groups[1].append(event)
                    elif event.end_time <= split:
                        groups[0].append(event)
                    else:
                        raise TrackEditConflict("Linked event crosses the split; correct it explicitly first.")
                for group in groups:
                    self._check_group(group)
                return self._apply(
                    session, project_id, video_id, "split", sources, subject_id,
                    ((codes[0], source.start_time, split), (codes[1], split, source.end_time)),
                    groups, actor, reason, split=split)
        except IntegrityError as exc:
            _translate_integrity(exc)

    def merge_tracks(self, project_id: int, video_id: int, first_track_id: int, second_track_id: int, *,
                     first_expected_revision: int, second_expected_revision: int,
                     merged_code: str, confirmed: bool, reviewer_id: str, reason: str,
                     max_gap_seconds: float = 0.0) -> TrackEditResult:
        """Consume two nonoverlapping, compatible Tracks; no interpolated evidence."""
        a = _integer(first_track_id, "first track ID")
        b = _integer(second_track_id, "second track ID")
        if a == b:
            raise TrackEditConflict("Cannot merge a Track with itself.")
        expected = {
            a: _integer(first_expected_revision, "first expected revision", maximum=_REVISION_MAX),
            b: _integer(second_expected_revision, "second expected revision", maximum=_REVISION_MAX),
        }
        code = _code(merged_code)
        gap_limit = _seconds(max_gap_seconds, "Maximum merge gap")
        actor, reason = _approval(confirmed, reviewer_id, reason)
        try:
            with self._session_factory() as session, session.begin():
                sources = self._lock_sources(session, project_id, video_id, expected)
                first, second = sources
                if first.end_time > second.start_time:
                    raise TrackEditConflict("Overlapping Tracks cannot be merged in Phase 10.4.")
                gap = second.start_time - first.end_time
                if gap > gap_limit:
                    raise TrackEditConflict("Merge gap exceeds the explicitly allowed maximum.")
                subject_id = self._validate_subject(session, project_id, sources)
                events = self._events(session, project_id, sources)
                self._check_group(events)
                return self._apply(
                    session, project_id, video_id, "merge", sources, subject_id,
                    ((code, first.start_time, second.end_time),), (events,), actor, reason,
                    gap=gap, gap_limit=gap_limit)
        except IntegrityError as exc:
            _translate_integrity(exc)

    @staticmethod
    def _apply(session, project_id, video_id, operation, sources, subject_id,
               specifications, groups, actor, reason, *, split=None, gap=None, gap_limit=None):
        # New outputs are explicitly researcher-edited records, not model proposals.
        results = [Track(video_id=video_id, track_code=code, start_time=start, end_time=end,
                         subject_id=subject_id, is_manual=True, tracker_name=None)
                   for code, start, end in specifications]
        session.add_all(results)
        # Flush first to detect reserved codes before mutating existing records.
        session.flush()
        now = datetime.now(timezone.utc)
        for source in sources:
            TrackService._advance(source)
            source.is_active = False
            source.archived_at = now
            source.archive_reason = reason
        second_source = sources[1] if len(sources) == 2 else None
        second_result = results[1] if len(results) == 2 else None
        row = TrackEditOperation(
            video_id=video_id, operation=operation,
            source_first_id=sources[0].id, source_first_revision=sources[0].revision,
            source_second_id=second_source.id if second_source else None,
            source_second_revision=second_source.revision if second_source else None,
            result_first_id=results[0].id, result_first_code=results[0].track_code,
            result_second_id=second_result.id if second_result else None,
            result_second_code=second_result.track_code if second_result else None,
            subject_id=subject_id, start_time=results[0].start_time, end_time=results[-1].end_time,
            split_time=split, merge_gap=gap, max_gap_seconds=gap_limit,
            moved_event_count=sum(len(group) for group in groups), reviewer_id=actor, reason=reason,
        )
        session.add(row)
        session.flush()
        for result, group in zip(results, groups):
            for event in group:
                session.add(TrackEditEventMove(operation_id=row.id, event_id=event.id,
                                               previous_track_id=event.track_id, new_track_id=result.id))
                event.track_id = result.id
        session.flush()
        return TrackEditResult(_record(row, project_id),
                               tuple(_snapshot(t, project_id) for t in sources),
                               tuple(_snapshot(t, project_id) for t in results))

    def get_operation(self, project_id: int, video_id: int, operation_id: int) -> TrackEditSnapshot:
        _integer(operation_id, "operation ID", maximum=_REVISION_MAX)
        with self._session_factory() as session, session.begin():
            _video(session, project_id, video_id)
            row = self._operation(session, video_id, operation_id)
            return _record(row, project_id)

    @staticmethod
    def _operation(session, video_id, operation_id):
        row = session.scalar(select(TrackEditOperation).where(
            TrackEditOperation.video_id == video_id, TrackEditOperation.id == operation_id))
        if row is None:
            raise EntityNotFoundError("Track edit operation not found in this video.")
        return row

    def list_operations(self, project_id: int, video_id: int, *, track_id: int | None = None,
                        after_id: int = 0, limit: int = 100) -> tuple[TrackEditSnapshot, ...]:
        _integer(after_id, "after ID", minimum=0, maximum=_REVISION_MAX)
        _integer(limit, "page limit", maximum=MAX_PAGE)
        if track_id is not None:
            _integer(track_id, "track ID")
        with self._session_factory() as session, session.begin():
            _video(session, project_id, video_id)
            query = select(TrackEditOperation).where(
                TrackEditOperation.video_id == video_id, TrackEditOperation.id > after_id)
            if track_id is not None:
                if TrackRepository(session).get_scoped(video_id, track_id) is None:
                    raise EntityNotFoundError("Track not found in this video.")
                query = query.where(_matches_track(track_id))
            return tuple(_record(r, project_id) for r in session.scalars(
                query.order_by(TrackEditOperation.id).limit(limit)))

    def list_event_moves(self, project_id: int, video_id: int, operation_id: int, *,
                         after_event_id: int = 0, limit: int = 100) -> tuple[TrackEditEventMoveSnapshot, ...]:
        _integer(operation_id, "operation ID", maximum=_REVISION_MAX)
        _integer(after_event_id, "after event ID", minimum=0)
        _integer(limit, "page limit", maximum=MAX_PAGE)
        with self._session_factory() as session, session.begin():
            _video(session, project_id, video_id)
            self._operation(session, video_id, operation_id)
            rows = session.scalars(select(TrackEditEventMove).where(
                TrackEditEventMove.operation_id == operation_id,
                TrackEditEventMove.event_id > after_event_id,
            ).order_by(TrackEditEventMove.event_id).limit(limit))
            return tuple(TrackEditEventMoveSnapshot(
                r.operation_id, r.event_id, r.previous_track_id, r.new_track_id) for r in rows)
