"""Transactional, researcher-authorized edits of stored image-plane points."""
from dataclasses import asdict, dataclass

from sqlalchemy import select, text

from src.database.models import (
    Trajectory, TrajectoryPoint, TrajectoryPointRevision, ResearchBoundingBox,
    BoundingBoxRevision, TrackingObservationRecord, TrackingRun, DetectionRun, DetectionFrame,
)
from src.database.repositories.trajectory_repository import TrajectoryRepository
from src.database.repositories.track_repository import TrackRepository
from src.services.exceptions import ValidationError, EntityNotFoundError
from src.services.track_service import TrackService, _integer, _REVISION_MAX
from src.services.track_edit_service import _approval
from src.services.trajectory_calculation_service import _scope
from src.trajectory import TrajectoryPointData, point_from_box


@dataclass(frozen=True)
class EditablePoint:
    point_id: int
    revision: int
    is_active: bool
    data: TrajectoryPointData


@dataclass(frozen=True)
class TrajectoryEditSnapshot:
    track_revision: int
    trajectory_revision: int  # zero means no stored trajectory
    points: tuple[EditablePoint, ...]


def _snapshot(row):
    return EditablePoint(row.id, row.revision, row.is_active, TrajectoryPointData(
        row.frame_number, row.timestamp, row.x, row.y, row.source,
        row.observation_id, row.box_revision_id, row.confidence))


def _validate_geometry(video, track, point):
    try:
        if not isinstance(point, TrajectoryPointData):
            raise ValueError("Expected TrajectoryPointData.")
        point.validate_in_video(fps=video.fps, width=video.width, height=video.height,
            duration=video.duration, track_start=track.start_time, track_end=track.end_time)
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc


def _validate_source(session, project_id, video, track, point):
    """New evidence must agree exactly with a current approved box or completed raw run."""
    _validate_geometry(video, track, point)
    try:
        TrajectoryRepository(session).validate_point(project_id, video.id, track.id, point)
        if point.source == "manual":
            return
        if point.source == "research_box":
            row = session.execute(select(ResearchBoundingBox, BoundingBoxRevision)
                .join(BoundingBoxRevision, BoundingBoxRevision.box_id == ResearchBoundingBox.id)
                .where(BoundingBoxRevision.id == point.box_revision_id,
                       ResearchBoundingBox.is_active.is_(True),
                       ResearchBoundingBox.revision == BoundingBoxRevision.revision)).one_or_none()
            if row is None:
                raise ValueError("Box revision is no longer current.")
            box, rev = row
            coords = (rev.x1, rev.y1, rev.x2, rev.y2)
            if coords != (box.x1, box.y1, box.x2, box.y2):
                raise ValueError("Box differs from revision.")
            confidence = None
        else:
            row = session.execute(select(TrackingObservationRecord, DetectionFrame)
                .join(DetectionFrame, DetectionFrame.id == TrackingObservationRecord.detection_frame_id)
                .join(TrackingRun, TrackingRun.id == TrackingObservationRecord.run_id)
                .join(DetectionRun, DetectionRun.id == TrackingRun.detection_run_id)
                .where(TrackingObservationRecord.id == point.observation_id,
                       TrackingObservationRecord.source == "detection",
                       TrackingRun.status == "completed", DetectionRun.status == "completed",
                       DetectionRun.timestamp_basis == "nominal_fps",
                       DetectionFrame.run_id == DetectionRun.id,
                       DetectionFrame.frame_width == video.width, DetectionFrame.frame_height == video.height)
                ).one_or_none()
            if row is None:
                raise ValueError("Observation is not completed nominal-frame detection evidence.")
            obs, _ = row
            coords = (obs.x1, obs.y1, obs.x2, obs.y2)
            confidence = obs.tracking_confidence
        expected = point_from_box(frame_number=point.frame_number, timestamp=point.timestamp,
            coordinates=coords, source=point.source, observation_id=point.observation_id,
            box_revision_id=point.box_revision_id, confidence=confidence,
            width=video.width, height=video.height)
        if expected != point:
            raise ValueError("Point differs from source centre or confidence.")
    except ValueError as exc:
        raise ValidationError(str(exc)) from exc


class TrajectoryPointEditService:
    def __init__(self, session_factory):
        if not callable(session_factory):
            raise TypeError("Expected session factory.")
        self._factory = session_factory
        self._track = TrackService(session_factory)

    def read(self, project_id, video_id, track_id, *, after_frame=-1, limit=500, include_deleted=False):
        _integer(after_frame, "after frame", minimum=-1, maximum=_REVISION_MAX)
        _integer(limit, "limit", maximum=10000)
        if type(include_deleted) is not bool:
            raise ValidationError("Expected Boolean include_deleted.")
        with self._factory() as session, session.begin():
            session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
            session.execute(text("SET TRANSACTION READ ONLY"))
            _, track = _scope(session, project_id, video_id, track_id)
            repo = TrajectoryRepository(session)
            trajectory = repo.get_for_track(project_id, video_id, track_id)
            rows = repo.list_points(project_id, video_id, track_id, after_frame=after_frame,
                                    limit=limit, include_inactive=include_deleted)
            return TrajectoryEditSnapshot(track.revision, trajectory.revision if trajectory else 0,
                                          tuple(_snapshot(r) for r in rows))

    def _locked(self, session, project_id, video_id, track_id, track_revision, trajectory_revision):
        _integer(trajectory_revision, "trajectory revision", minimum=0, maximum=_REVISION_MAX)
        video, track = self._track._locked(session, project_id, video_id, track_id, track_revision)
        if not track.is_active or TrackRepository(session).is_consumed(track_id):
            raise ValidationError("Track is archived or consumed.")
        trajectory = session.scalar(select(Trajectory).where(
            Trajectory.track_id == track_id).with_for_update())
        if (trajectory.revision if trajectory else 0) != trajectory_revision:
            raise ValidationError("Stale trajectory revision; reload before editing.")
        if trajectory_revision == _REVISION_MAX:
            raise ValidationError("Trajectory revision exhausted.")
        return video, track, trajectory

    @staticmethod
    def _record(session, track, trajectory, row, operation, before, actor, reason):
        TrackService._advance(track)
        after = _snapshot(row)
        evidence = before.data if before is not None else after.data
        session.add(TrajectoryPointRevision(point_id=row.id, point_revision=row.revision,
            trajectory_revision=trajectory.revision, track_revision=track.revision,
            operation=operation, before=asdict(before) if before else None, after=asdict(after),
            observation_id=evidence.observation_id, box_revision_id=evidence.box_revision_id,
            reviewer_id=actor, reason=reason))
        session.flush()
        return TrajectoryEditSnapshot(track.revision, trajectory.revision, (after,))

    def add_point(self, project_id, video_id, track_id, *, point, expected_track_revision,
                  expected_trajectory_revision, confirmed, reviewer_id, reason):
        actor, reason = _approval(confirmed, reviewer_id, reason)
        with self._factory() as session, session.begin():
            video, track, trajectory = self._locked(session, project_id, video_id, track_id,
                expected_track_revision, expected_trajectory_revision)
            _validate_source(session, project_id, video, track, point)
            if trajectory is None:
                trajectory = Trajectory(track_id=track.id, revision=1)
                session.add(trajectory)
                session.flush()
            else:
                if session.scalar(select(TrajectoryPoint.id).where(
                    TrajectoryPoint.trajectory_id == trajectory.id,
                    TrajectoryPoint.frame_number == point.frame_number)) is not None:
                    raise ValidationError("Frame reserved; move or restore existing point.")
                trajectory.revision += 1
            row = TrajectoryPoint(trajectory_id=trajectory.id, **asdict(point), revision=1, is_active=True)
            session.add(row)
            session.flush()
            return self._record(session, track, trajectory, row, "create", None, actor, reason)

    def change_point(self, project_id, video_id, track_id, point_id, *, operation,
                     expected_track_revision, expected_trajectory_revision, expected_point_revision,
                     confirmed, reviewer_id, reason, coordinates=None):
        actor, reason = _approval(confirmed, reviewer_id, reason)
        _integer(point_id, "point ID", maximum=_REVISION_MAX)
        _integer(expected_point_revision, "point revision", maximum=_REVISION_MAX)
        if operation not in ("move", "delete", "restore") or (operation != "move" and coordinates is not None):
            raise ValidationError("Invalid point operation or coordinates.")
        with self._factory() as session, session.begin():
            video, track, trajectory = self._locked(session, project_id, video_id, track_id,
                expected_track_revision, expected_trajectory_revision)
            row = None if trajectory is None else session.scalar(select(TrajectoryPoint).where(
                TrajectoryPoint.id == point_id, TrajectoryPoint.trajectory_id == trajectory.id).with_for_update())
            if row is None:
                raise EntityNotFoundError("Point not found in trajectory.")
            if row.revision != expected_point_revision or row.revision == _REVISION_MAX:
                raise ValidationError("Stale or exhausted point revision.")
            if row.is_active != (operation != "restore"):
                raise ValidationError("Invalid point state transition.")
            before = _snapshot(row)
            if operation == "move":
                try:
                    if not isinstance(coordinates, (tuple, list)) or len(coordinates) != 2:
                        raise ValueError("Expected (x, y).")
                    point = TrajectoryPointData(row.frame_number, row.timestamp, *coordinates, "manual")
                except ValueError as exc:
                    raise ValidationError(str(exc)) from exc
                _validate_geometry(video, track, point)
                if (row.x, row.y) == (point.x, point.y):
                    raise ValidationError("Point coordinates unchanged.")
                row.x, row.y, row.source = point.x, point.y, "manual"
                row.observation_id = row.box_revision_id = row.confidence = None
            elif operation == "restore":
                # Restore historical evidence, not the current box geometry.
                _validate_geometry(video, track, before.data)
            row.is_active = operation != "delete"
            row.revision += 1
            trajectory.revision += 1
            return self._record(session, track, trajectory, row, operation, before, actor, reason)
