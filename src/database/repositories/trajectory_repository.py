"""Read-only scoped trajectory queries and evidence guards for Track services."""
from sqlalchemy import or_, select

from src.database.models import Track, Video, Trajectory, TrajectoryPoint


class TrajectoryRepository:
    def __init__(self, session):
        self.session = session

    def get_for_track(self, project_id: int, video_id: int, track_id: int):
        """Return the trajectory only inside the specified project/video/Track."""
        return self.session.scalar(
            select(Trajectory).join(Track, Trajectory.track_id == Track.id)
            .join(Video, Track.video_id == Video.id)
            .where(Video.project_id == project_id, Video.id == video_id, Track.id == track_id)
        )

    def list_points(self, project_id, video_id, track_id, *,
                    after_frame=-1, limit=500, include_inactive=False):
        """Keyset page in ascending frame order, without loading all points."""
        if (type(after_frame) is not int or not -1 <= after_frame <= 2**63-1
                or type(limit) is not int or not 1 <= limit <= 10000
                or type(include_inactive) is not bool):
            raise ValueError("Invalid trajectory page parameters.")
        q = (select(TrajectoryPoint).join(Trajectory)
             .join(Track, Trajectory.track_id == Track.id).join(Video, Track.video_id == Video.id)
             .where(Video.project_id == project_id, Video.id == video_id, Track.id == track_id,
                    TrajectoryPoint.frame_number > after_frame))
        if not include_inactive:
            q = q.where(TrajectoryPoint.is_active.is_(True))
        return list(self.session.scalars(q.order_by(TrajectoryPoint.frame_number).limit(limit)))

    def exists(self, track_id):
        """Used while the owning Track is locked, including empty trajectories."""
        return self.session.scalar(
            select(Trajectory.id).where(Trajectory.track_id == track_id)
        ) is not None

    def excludes_points(self, track_id, start, end):
        """Include inactive points because they may be recovered in a later phase."""
        return self.session.scalar(
            select(TrajectoryPoint.id).join(Trajectory)
            .where(Trajectory.track_id == track_id,
                   or_(TrajectoryPoint.timestamp < start, TrajectoryPoint.timestamp > end)).limit(1)
        ) is not None

    def validate_point(self, project_id, video_id, track_id, point):
        """Validate point value and source scope; does not write or approve.

        A tracker observation can be checked against video/frame and geometry,
        but it is NOT evidence of a confirmed Track/Subject identity. A future
        writer must require researcher approval and lock the owning Track.
        """
        from src.database.models import (
            BoundingBoxRevision, ResearchBoundingBox, TrackingObservationRecord,
            DetectionFrame, DetectionRun,
        )
        from src.trajectory import TrajectoryPointData

        if not isinstance(point, TrajectoryPointData):
            raise TypeError("Expected TrajectoryPointData.")
        row = self.session.execute(
            select(Track, Video).join(Video, Track.video_id == Video.id)
            .where(Video.project_id == project_id, Video.id == video_id, Track.id == track_id)
        ).one_or_none()
        if row is None:
            raise ValueError("Track not found in project/video.")
        track, video = row
        point.validate_in_video(fps=video.fps, width=video.width, height=video.height,
                               duration=video.duration, track_start=track.start_time, track_end=track.end_time)
        if point.source == "research_box":
            evidence = self.session.scalar(
                select(BoundingBoxRevision).join(ResearchBoundingBox)
                .where(BoundingBoxRevision.id == point.box_revision_id,
                       ResearchBoundingBox.track_id == track_id,
                       ResearchBoundingBox.frame_number == point.frame_number,
                       ResearchBoundingBox.timestamp == point.timestamp,
                       BoundingBoxRevision.is_active.is_(True))
            )
            if evidence is None:
                raise ValueError("Box revision is outside the Track/frame or inactive.")
        if point.source == "tracking_observation":
            evidence = self.session.scalar(
                select(TrackingObservationRecord)
                .join(DetectionFrame, TrackingObservationRecord.detection_frame_id == DetectionFrame.id)
                .join(DetectionRun, DetectionFrame.run_id == DetectionRun.id)
                .where(TrackingObservationRecord.id == point.observation_id,
                       DetectionRun.video_id == video_id,
                       DetectionFrame.frame_index == point.frame_number,
                       DetectionFrame.timestamp_seconds == point.timestamp,
                       TrackingObservationRecord.x1.is_not(None))
            )
            if evidence is None:
                raise ValueError("Observation is outside the video/frame or has no geometry.")
        return point
