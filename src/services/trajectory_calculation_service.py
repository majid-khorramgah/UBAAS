"""Read-only scoped centre-point previews and image-plane movement reports."""
from dataclasses import dataclass

from sqlalchemy import select, text, and_

from src.database.models import (
    Track, ResearchBoundingBox, BoundingBoxRevision, TrackingRun, TrackingProposal,
    TrackingObservationRecord, DetectionRun, DetectionFrame, TrajectoryPoint,
)
from src.database.repositories.trajectory_repository import TrajectoryRepository
from src.services.exceptions import ValidationError, EntityNotFoundError
from src.services.track_service import _integer, _video, _REVISION_MAX
from src.trajectory import (
    TrajectoryPointData, MotionPolicy, MotionSegment, point_from_box, calculate_motion, EndpointScope,
)
from src.trajectory.models import _number

MAX_POINTS = 10000


@dataclass(frozen=True)
class TrajectoryCalculationReport:
    project_id: int
    video_id: int
    track_id: int
    track_revision: int
    source: str
    run_id: int | None
    tracker_id: int | None
    first_frame: int
    last_frame: int | None
    policy: MotionPolicy
    points: tuple[TrajectoryPointData, ...]
    segments: tuple[MotionSegment, ...]
    # Appended optional metadata preserves older positional report construction.
    scope: EndpointScope | None = None
    subject_id: int | None = None
    track_code: str | None = None


def _validate_request(first_frame, last_frame, max_points, policy):
    _integer(first_frame, "first frame", minimum=0, maximum=_REVISION_MAX)
    if last_frame is not None:
        _integer(last_frame, "last frame", minimum=first_frame, maximum=_REVISION_MAX)
    _integer(max_points, "max points", maximum=MAX_POINTS)
    if not isinstance(policy, MotionPolicy):
        raise ValidationError("Expected MotionPolicy.")


def _scope(session, project_id, video_id, track_id):
    video = _video(session, project_id, video_id)
    _integer(track_id, "Track ID")
    track = session.scalar(select(Track).where(Track.id == track_id, Track.video_id == video_id))
    if track is None:
        raise EntityNotFoundError("Track not found in video.")
    try:
        # Validate even for an empty result.
        if (_number(video.fps, "fps") <= 0 or _number(video.duration, "duration") <= 0
                or type(video.width) is not int or video.width <= 0
                or type(video.height) is not int or video.height <= 0
                or not _number(track.start_time, "start") <= _number(track.end_time, "end") <= video.duration):
            raise ValueError("Invalid metadata.")
    except ValueError as exc:
        raise ValidationError("Known positive CFR video metadata and valid Track interval required.") from exc
    return video, track


def _window(query, frame, first, last):
    query = query.where(frame >= first)
    if last is not None:
        query = query.where(frame <= last)
    return query.order_by(frame)


def _bounded(session, query, max_points):
    rows = list(session.execute(query.limit(max_points + 1)))
    if len(rows) > max_points:
        raise ValidationError("Point limit exceeded; select a smaller frame interval.")
    return rows


def _validate_geometry(point, video, track):
    return point.validate_in_video(fps=video.fps, width=video.width, height=video.height,
                                   duration=video.duration, track_start=track.start_time, track_end=track.end_time)


class TrajectoryCalculationService:
    """One consistent PostgreSQL read-only snapshot; never creates/edits a path.

    A raw tracking preview must explicitly select an algorithm run and local
    tracker ID. This is not a confirmed link to a research Track or Subject.
    """
    def __init__(self, session_factory):
        if not callable(session_factory):
            raise TypeError("Expected session factory.")
        self._session_factory = session_factory

    def _read(self, project_id, video_id, track_id, source, *,
              first_frame, last_frame, max_points, policy, run_id=None, tracker_id=None):
        _validate_request(first_frame, last_frame, max_points, policy)
        with self._session_factory() as session, session.begin():
            session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
            session.execute(text("SET TRANSACTION READ ONLY"))
            return self._read_snapshot(session, project_id, video_id, track_id, source,
                                       first_frame=first_frame, last_frame=last_frame,
                                       max_points=max_points, policy=policy, run_id=run_id, tracker_id=tracker_id)

    def _read_snapshot(self, session, project_id, video_id, track_id, source, *,
                       first_frame, last_frame, max_points, policy, run_id=None, tracker_id=None):
        """Internal reader for an already active read-only snapshot."""
        _validate_request(first_frame, last_frame, max_points, policy)
        video, track = _scope(session, project_id, video_id, track_id)
        points = []
        try:
            if source == "research_box":
                # LEFT join catches missing current journal revisions rather
                # than silently omitting a corrupted active box.
                query = (select(ResearchBoundingBox, BoundingBoxRevision)
                         .outerjoin(BoundingBoxRevision, and_(
                             BoundingBoxRevision.box_id == ResearchBoundingBox.id,
                             BoundingBoxRevision.revision == ResearchBoundingBox.revision))
                         .where(ResearchBoundingBox.track_id == track.id,
                                ResearchBoundingBox.is_active.is_(True)))
                for box, rev in _bounded(session, _window(query, ResearchBoundingBox.frame_number,
                                                           first_frame, last_frame), max_points):
                    coords = (box.x1, box.y1, box.x2, box.y2)
                    if (rev is None or not rev.is_active
                            or coords != (rev.x1, rev.y1, rev.x2, rev.y2)):
                        raise ValueError("Active box differs from its current revision.")
                    points.append(_validate_geometry(point_from_box(
                        frame_number=box.frame_number, timestamp=box.timestamp, coordinates=coords,
                        source="research_box", box_revision_id=rev.id, width=video.width, height=video.height),
                        video, track))
            elif source == "tracking_observation":
                _integer(run_id, "run ID", maximum=_REVISION_MAX)
                _integer(tracker_id, "tracker ID", minimum=0, maximum=_REVISION_MAX)
                parent = session.execute(
                    select(TrackingRun, DetectionRun).join(DetectionRun, TrackingRun.detection_run_id == DetectionRun.id)
                    .where(TrackingRun.id == run_id, DetectionRun.video_id == video_id)
                ).one_or_none()
                if parent is None:
                    raise EntityNotFoundError("Tracking run not found in video.")
                run, detector = parent
                if run.status != "completed" or detector.status != "completed" or detector.timestamp_basis != "nominal_fps":
                    raise ValidationError("Preview requires completed runs with nominal CFR timestamps.")
                if session.get(TrackingProposal, (run_id, tracker_id)) is None:
                    raise EntityNotFoundError("Tracker proposal not found in run.")
                query = (select(TrackingObservationRecord, DetectionFrame)
                         .join(DetectionFrame, TrackingObservationRecord.detection_frame_id == DetectionFrame.id)
                         .where(TrackingObservationRecord.run_id == run_id,
                                TrackingObservationRecord.tracker_id == tracker_id,
                                TrackingObservationRecord.source == "detection",
                                DetectionFrame.run_id == detector.id,
                                DetectionFrame.timestamp_seconds >= track.start_time,
                                DetectionFrame.timestamp_seconds <= track.end_time))
                for obs, frame in _bounded(session, _window(query, DetectionFrame.frame_index,
                                                              first_frame, last_frame), max_points):
                    if (frame.frame_width, frame.frame_height) != (video.width, video.height):
                        raise ValueError("Source frame dimensions differ from video.")
                    points.append(_validate_geometry(point_from_box(
                        frame_number=frame.frame_index, timestamp=frame.timestamp_seconds,
                        coordinates=(obs.x1,obs.y1,obs.x2,obs.y2), source="tracking_observation",
                        observation_id=obs.id, confidence=obs.tracking_confidence,
                        width=video.width,height=video.height), video, track))
            else:  # stored active points, no recomputation of manually edited coordinates
                repo = TrajectoryRepository(session)
                trajectory = repo.get_for_track(project_id, video_id, track_id)
                if trajectory is not None:
                    query = select(TrajectoryPoint).where(
                        TrajectoryPoint.trajectory_id == trajectory.id, TrajectoryPoint.is_active.is_(True))
                    for (row,) in _bounded(session, _window(query, TrajectoryPoint.frame_number,
                                                          first_frame, last_frame), max_points):
                        point = TrajectoryPointData(row.frame_number,row.timestamp,row.x,row.y,row.source,
                                                    row.observation_id,row.box_revision_id,row.confidence)
                        points.append(repo.validate_point(project_id, video_id, track_id, point))
            points = tuple(points)
            segments = calculate_motion(points, policy=policy)
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc
        return TrajectoryCalculationReport(project_id, video_id, track_id, track.revision, source,
                                           run_id, tracker_id, first_frame, last_frame, policy, points, segments,
                                           EndpointScope(video.width, video.height, video.fps, video.duration,
                                                         track.start_time, track.end_time),
                                           track.subject_id, track.track_code)

    def preview_boxes(self, project_id, video_id, track_id, *, first_frame=0, last_frame=None,
                      max_points=MAX_POINTS, policy=MotionPolicy()):
        return self._read(project_id,video_id,track_id,"research_box",first_frame=first_frame,
                          last_frame=last_frame,max_points=max_points,policy=policy)

    def preview_tracking(self, project_id, video_id, track_id, *, run_id, tracker_id,
                         first_frame=0,last_frame=None,max_points=MAX_POINTS,policy=MotionPolicy()):
        return self._read(project_id,video_id,track_id,"tracking_observation",run_id=run_id,
                          tracker_id=tracker_id,first_frame=first_frame,last_frame=last_frame,
                          max_points=max_points,policy=policy)

    def analyze_stored(self, project_id, video_id, track_id, *, first_frame=0,last_frame=None,
                       max_points=MAX_POINTS,policy=MotionPolicy()):
        return self._read(project_id,video_id,track_id,"stored",first_frame=first_frame,
                          last_frame=last_frame,max_points=max_points,policy=policy)
