
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from src.database.models import BehaviouralEvent, Track, TrackAssignmentDecision, TrackEditOperation, Video
from src.database.repositories.subject_repository import SubjectRepository


class TrackRepository:
    """Database operations for pedestrian tracks."""

    def __init__(self, session: Session):
        self.session = session

    def _require_active_target(self, video_id: int, subject_id: int | None) -> None:
        if subject_id is not None:
            subject = SubjectRepository(self.session).lock_subject(subject_id)
            if subject is not None:
                if not subject.is_active:
                    raise ValueError("Cannot assign a track to an archived subject.")
                project_id = self.session.scalar(select(Video.project_id).where(Video.id == video_id))
                if project_id is not None and subject.project_id != project_id:
                    raise ValueError("Track and subject must belong to the same project.")

    def has_conflicting_events(self, track: Track, project_id: int, subject_id: int) -> bool:
        """Call with the Track locked; never rewrite existing event identities."""
        return self.session.scalar(select(BehaviouralEvent.id).where(
            BehaviouralEvent.track_id == track.id,
            or_(
                BehaviouralEvent.project_id != project_id,
                BehaviouralEvent.video_id != track.video_id,
                BehaviouralEvent.subject_id != subject_id,
            ),
        ).limit(1)) is not None

    def has_assignment_history(self, track_id: int) -> bool:
        return self.session.scalar(select(TrackAssignmentDecision.id).where(
            TrackAssignmentDecision.track_id == track_id
        ).limit(1)) is not None

    def is_consumed(self, track_id: int) -> bool:
        """Applied sources and undone outputs are suspended, not restorable normally."""
        from src.database.track_revision_models import TrackTopologyRevision
        rows = self.session.scalars(select(TrackEditOperation).where(or_(
            TrackEditOperation.source_first_id == track_id,
            TrackEditOperation.source_second_id == track_id,
            TrackEditOperation.result_first_id == track_id,
            TrackEditOperation.result_second_id == track_id,
        )))
        for row in rows:
            latest = self.session.scalar(select(TrackTopologyRevision.operation).where(
                TrackTopologyRevision.target_id == row.id
            ).order_by(TrackTopologyRevision.id.desc()).limit(1))
            applied = latest != "undo"
            if applied and track_id in (row.source_first_id, row.source_second_id):
                return True
            if not applied and track_id in (row.result_first_id, row.result_second_id):
                return True
        return False

    def has_edit_history(self, track_id: int) -> bool:
        return self.session.scalar(select(TrackEditOperation.id).where(or_(
            TrackEditOperation.source_first_id == track_id,
            TrackEditOperation.source_second_id == track_id,
            TrackEditOperation.result_first_id == track_id,
            TrackEditOperation.result_second_id == track_id,
        )).limit(1)) is not None

    def create(
        self,
        video_id: int,
        track_code: str,
        start_time: float,
        end_time: float,
        subject_id: int | None = None,
        tracker_name: str | None = None,
        is_manual: bool = False,
    ) -> Track:
        self._require_active_target(video_id, subject_id)
        track = Track(
            video_id=video_id,
            track_code=track_code,
            start_time=start_time,
            end_time=end_time,
            subject_id=subject_id,
            tracker_name=tracker_name,
            is_manual=is_manual,
        )

        self.session.add(track)
        self.session.flush()

        return track

    def get_by_id(self, track_id: int) -> Track | None:
        statement = select(Track).where(Track.id == track_id)
        return self.session.scalar(statement)

    def get_by_video(self, video_id: int) -> list[Track]:
        statement = (
            select(Track)
            .where(Track.video_id == video_id)
            .order_by(Track.start_time)
        )

        return list(self.session.scalars(statement).all())

    def get_by_subject(self, subject_id: int) -> list[Track]:
        statement = (
            select(Track)
            .where(Track.subject_id == subject_id)
            .order_by(Track.start_time)
        )

        return list(self.session.scalars(statement).all())

    def get_scoped(self, video_id: int, track_id: int) -> Track | None:
        return self.session.scalar(select(Track).where(
            Track.video_id == video_id, Track.id == track_id
        ))

    def lock_track(self, track_id: int, *, video_id: int | None = None) -> Track | None:
        statement = select(Track).where(Track.id == track_id)
        if video_id is not None:
            statement = statement.where(Track.video_id == video_id)
        return self.session.scalar(
            statement.with_for_update().execution_options(populate_existing=True)
        )

    def list_page(self, video_id: int, *, is_active: bool | None,
                  after_id: int, limit: int) -> list[Track]:
        statement = select(Track).where(Track.video_id == video_id, Track.id > after_id)
        if is_active is not None:
            statement = statement.where(Track.is_active == is_active)
        return list(self.session.scalars(statement.order_by(Track.id).limit(limit)))

    def assign_subject(
        self,
        track_id: int,
        subject_id: int | None,
    ) -> Track | None:
        track = self.lock_track(track_id)

        if track is None:
            return None

        # Keep historical links unchanged; an archived track is read-only.
        # Lock order is Track then Subject for assignment/annotation paths.
        # Legacy compatibility only; approved links must use TrackService.
        if track.subject_id != subject_id:
            if not track.is_active:
                raise ValueError("Cannot change the subject of an archived track.")
            if track.revision == 2**63 - 1:
                raise ValueError("Track revision limit reached.")
            if self.has_assignment_history(track.id) or self.has_edit_history(track.id):
                raise ValueError("Use TrackService for researcher-approved assignment changes.")
            self._require_active_target(track.video_id, subject_id)
            if subject_id is not None:
                project_id = self.session.scalar(select(Video.project_id).where(Video.id == track.video_id))
                if self.has_conflicting_events(track, project_id, subject_id):
                    raise ValueError("Assignment conflicts with an existing linked event.")
            track.subject_id = subject_id
            track.revision += 1
            self.session.flush()

        return track

    def delete(self, track_id: int) -> bool:
        """Legacy deletion for unlinked, unreferenced tracks; prefer archive."""
        track = self.lock_track(track_id)

        if track is None:
            return False

        from src.database.models import ResearchBoundingBox, ResearchTrackState, TrackLifecycleRevision, Trajectory
        has_research_history = any(self.session.scalar(select(model.id).where(
            model.track_id == track.id).limit(1)) is not None
            for model in (ResearchBoundingBox, ResearchTrackState, TrackLifecycleRevision, Trajectory))
        if has_research_history or self.has_edit_history(track.id) or self.has_assignment_history(track.id) or track.subject_id is not None or self.session.scalar(
            select(BehaviouralEvent.id).where(BehaviouralEvent.track_id == track_id).limit(1)
        ) is not None:
            raise ValueError("Cannot delete a linked, referenced or reviewed track; archive instead.")
        self.session.delete(track)
        self.session.flush()

        return True
