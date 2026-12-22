"""Validated trajectory history and atomic append-only recovery of historical versions."""
from dataclasses import asdict, dataclass, replace
from itertools import groupby

from sqlalchemy import select, text

from src.database.models import Trajectory, TrajectoryPoint, TrajectoryPointRevision, BoundingBoxRevision
from src.database.repositories.trajectory_repository import TrajectoryRepository
from src.services.exceptions import ValidationError, EntityNotFoundError
from src.services.track_service import TrackService, _integer, _REVISION_MAX
from src.services.track_edit_service import _approval
from src.services.trajectory_calculation_service import _scope
from src.services.trajectory_point_edit_service import (
    EditablePoint, TrajectoryEditSnapshot, TrajectoryPointEditService, _snapshot, _validate_source,
)
from src.trajectory import TrajectoryPointData, point_from_box

MAX_POINTS = 10000
MAX_HISTORY = 100000


@dataclass(frozen=True)
class TrajectoryRevisionEntry:
    trajectory_revision: int
    track_revision: int
    operation: str
    recovered_from_revision: int | None
    reviewer_id: str
    reason: str
    changes: tuple[tuple[EditablePoint | None, EditablePoint], ...]


@dataclass(frozen=True)
class TrajectoryHistory:
    track_revision: int
    trajectory_revision: int
    earliest_revision: int
    entries: tuple[TrajectoryRevisionEntry, ...]


@dataclass(frozen=True)
class TrajectoryRecoveryPreview:
    track_revision: int
    trajectory_revision: int
    target_revision: int
    target_points: tuple[EditablePoint, ...]
    changes: tuple[tuple[EditablePoint, EditablePoint], ...]


def _decode(value):
    if not isinstance(value, dict) or set(value) != {"point_id", "revision", "is_active", "data"}:
        raise ValueError("Invalid history snapshot.")
    if type(value["is_active"]) is not bool:
        raise ValueError("Invalid history status.")
    for name in ("point_id", "revision"):
        if type(value[name]) is not int or not 1 <= value[name] <= _REVISION_MAX:
            raise ValueError("Invalid history revision or ID.")
    data = value["data"]
    if not isinstance(data, dict) or set(data) != set(TrajectoryPointData.__dataclass_fields__):
        raise ValueError("Invalid history point data.")
    return EditablePoint(value["point_id"], value["revision"], value["is_active"], TrajectoryPointData(**data))


def _identity(p):
    return p.point_id, p.data.frame_number, p.data.timestamp


def _content(p):
    return p.is_active, p.data


def _validate_transition(row, before, after):
    if after.point_id != row.point_id or after.revision != row.point_revision:
        raise ValueError("History row differs from snapshot.")
    if row.operation == "create":
        if before is not None or after.revision != 1 or not after.is_active:
            raise ValueError("Invalid creation history.")
    else:
        if before is None or _identity(before) != _identity(after) or after.revision != before.revision + 1:
            raise ValueError("Broken point revision chain.")
        if row.operation == "move":
            if not before.is_active or not after.is_active or after.data.source != "manual" or (
                    before.data.x, before.data.y) == (after.data.x, after.data.y):
                raise ValueError("Invalid move history.")
        elif row.operation in ("delete", "restore"):
            if before.data != after.data or before.is_active == after.is_active or after.is_active != (row.operation == "restore"):
                raise ValueError("Invalid visibility history.")
        elif row.operation == "recover":
            if _content(before) == _content(after):
                raise ValueError("Empty recovery change.")
        else:
            raise ValueError("Unknown history operation.")
    evidence = (before or after).data
    if (row.observation_id, row.box_revision_id) != (evidence.observation_id, evidence.box_revision_id):
        raise ValueError("History evidence reference differs from snapshot.")


def _load(session, trajectory, track, *, lock=False):
    q = select(TrajectoryPoint).where(TrajectoryPoint.trajectory_id == trajectory.id).order_by(TrajectoryPoint.id)
    if lock:
        q = q.with_for_update()
    points = list(session.scalars(q.limit(MAX_POINTS + 1)))
    journal = list(session.scalars(select(TrajectoryPointRevision).join(TrajectoryPoint)
        .where(TrajectoryPoint.trajectory_id == trajectory.id)
        .order_by(TrajectoryPointRevision.trajectory_revision, TrajectoryPointRevision.point_id)
        .limit(MAX_HISTORY + 1)))
    if len(points) > MAX_POINTS or len(journal) > MAX_HISTORY:
        raise ValidationError("Trajectory history exceeds safe recovery limits.")
    try:
        current = {p.id: _snapshot(p) for p in points}
        state = current.copy()
        entries = []
        expected = trajectory.revision
        previous_track_revision = track.revision + 1
        for revision, batch_iter in groupby(reversed(journal), key=lambda r: r.trajectory_revision):
            batch = list(batch_iter)
            row = batch[0]
            meta = (row.track_revision, row.operation, row.recovered_from_revision, row.reviewer_id, row.reason)
            if revision != expected or not 1 <= row.track_revision < previous_track_revision:
                raise ValueError("Broken trajectory revision chain.")
            if row.operation != "recover" and len(batch) != 1:
                raise ValueError("Only recovery can change multiple points per revision.")
            if row.operation == "recover":
                if type(row.recovered_from_revision) is not int or not 0 <= row.recovered_from_revision < revision:
                    raise ValueError("Invalid recovery target.")
            elif row.recovered_from_revision is not None:
                raise ValueError("Unexpected recovery target.")
            changes = []
            seen = set()
            for item in batch:
                if item.point_id in seen or meta != (item.track_revision, item.operation,
                        item.recovered_from_revision, item.reviewer_id, item.reason):
                    raise ValueError("Inconsistent revision group.")
                seen.add(item.point_id)
                before = _decode(item.before) if item.before is not None else None
                after = _decode(item.after)
                _validate_transition(item, before, after)
                if state.get(item.point_id) != after:
                    raise ValueError("History does not match stored point or previous revision.")
                if before is None:
                    del state[item.point_id]
                else:
                    state[item.point_id] = before
                changes.append((before, after))
            entries.append(TrajectoryRevisionEntry(revision, *meta, tuple(reversed(changes))))
            expected -= 1
            previous_track_revision = row.track_revision
        if expected == 0 and state:
            raise ValueError("Revision zero must precede all points.")
        entries.reverse()
        # Validate recovery targets by per-point version timeline, with binary lookup.
        from bisect import bisect_right
        versions = {pid: ([expected], [p]) for pid, p in state.items()}
        for entry in entries:
            for before, after in entry.changes:
                if entry.operation == "recover":
                    target = entry.recovered_from_revision
                    if target < expected:
                        raise ValueError("Recovery target predates available history.")
                    revs, vals = versions.get(after.point_id, ([], []))
                    index = bisect_right(revs, target) - 1
                    old = vals[index] if index >= 0 else None
                    desired = _content(old) if old else (False, before.data)
                    if _content(after) != desired:
                        raise ValueError("Recovery differs from recorded target.")
                revs, vals = versions.setdefault(after.point_id, ([], []))
                revs.append(entry.trajectory_revision)
                vals.append(after)
        return points, current, TrajectoryHistory(track.revision, trajectory.revision, expected, tuple(entries))
    except (ValueError, TypeError, KeyError) as exc:
        raise ValidationError(f"Inconsistent trajectory history: {exc}") from exc


def _preview(current, history, target):
    _integer(target, "target revision", minimum=history.earliest_revision, maximum=history.trajectory_revision)
    state = current.copy()
    for entry in reversed(history.entries):
        if entry.trajectory_revision <= target:
            break
        for before, after in entry.changes:
            if before is None:
                del state[after.point_id]
            else:
                state[after.point_id] = before
    changes = []
    for pid, old in sorted(current.items()):
        desired = state.get(pid, replace(old, is_active=False))
        if _content(desired) != _content(old):
            changes.append((old, replace(desired, revision=old.revision+1)))
    return TrajectoryRecoveryPreview(history.track_revision, history.trajectory_revision, target,
        tuple(sorted(state.values(), key=lambda p: p.data.frame_number)), tuple(changes))


def _validate_recovery_point(session, project_id, video, track, p):
    # Historical approved boxes remain valid evidence even after a later correction.
    if p.source != "research_box":
        _validate_source(session, project_id, video, track, p)
        return
    try:
        TrajectoryRepository(session).validate_point(project_id, video.id, track.id, p)
        rev = session.get(BoundingBoxRevision, p.box_revision_id)
        if p != point_from_box(frame_number=p.frame_number, timestamp=p.timestamp, source=p.source,
                box_revision_id=p.box_revision_id, coordinates=(rev.x1,rev.y1,rev.x2,rev.y2),
                width=video.width,height=video.height):
            raise ValueError("Historical box centre differs.")
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc


class TrajectoryRevisionService:
    def __init__(self, session_factory):
        if not callable(session_factory):
            raise TypeError("Expected session factory.")
        self._factory = session_factory
        self._editor = TrajectoryPointEditService(session_factory)

    def _read(self, project_id, video_id, track_id, target=None):
        with self._factory() as session, session.begin():
            session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
            session.execute(text("SET TRANSACTION READ ONLY"))
            _, track = _scope(session, project_id, video_id, track_id)
            trajectory = TrajectoryRepository(session).get_for_track(project_id, video_id, track_id)
            if trajectory is None:
                raise EntityNotFoundError("Stored trajectory not found.")
            _, current, history = _load(session, trajectory, track)
            return history if target is None else _preview(current, history, target)

    def history(self, project_id, video_id, track_id):
        return self._read(project_id, video_id, track_id)

    def preview(self, project_id, video_id, track_id, *, target_revision):
        _integer(target_revision, "target revision", minimum=0, maximum=_REVISION_MAX)
        return self._read(project_id, video_id, track_id, target_revision)

    def recover(self, project_id, video_id, track_id, *, target_revision, expected_track_revision,
                expected_trajectory_revision, confirmed, reviewer_id, reason):
        actor, reason = _approval(confirmed, reviewer_id, reason)
        _integer(target_revision, "target revision", minimum=0, maximum=_REVISION_MAX)
        with self._factory() as session, session.begin():
            video, track, trajectory = self._editor._locked(session, project_id, video_id, track_id,
                expected_track_revision, expected_trajectory_revision)
            if trajectory is None:
                raise EntityNotFoundError("Stored trajectory not found.")
            points, current, history = _load(session, trajectory, track, lock=True)
            plan = _preview(current, history, target_revision)
            if not plan.changes:
                raise ValidationError("Recovery would not change the trajectory.")
            if sum(len(e.changes) for e in history.entries) + len(plan.changes) > MAX_HISTORY:
                raise ValidationError("Recovery would exceed history limit.")
            rows = {p.id:p for p in points}
            for before, after in plan.changes:
                if before.revision == _REVISION_MAX:
                    raise ValidationError("Point revision exhausted.")
                _validate_recovery_point(session, project_id, video, track, after.data)
            TrackService._advance(track)
            trajectory.revision += 1
            for before, after in plan.changes:
                row = rows[before.point_id]
                for field in ("x", "y", "source", "observation_id", "box_revision_id", "confidence"):
                    setattr(row, field, getattr(after.data, field))
                row.is_active, row.revision = after.is_active, after.revision
                session.add(TrajectoryPointRevision(point_id=row.id, point_revision=row.revision,
                    trajectory_revision=trajectory.revision, track_revision=track.revision,
                    operation="recover", recovered_from_revision=target_revision,
                    before=asdict(before), after=asdict(after), observation_id=before.data.observation_id,
                    box_revision_id=before.data.box_revision_id, reviewer_id=actor, reason=reason))
            session.flush()
            return TrajectoryEditSnapshot(track.revision, trajectory.revision, tuple(a for _,a in plan.changes))
