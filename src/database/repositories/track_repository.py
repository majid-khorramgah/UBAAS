
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.database.models import BehaviouralEvent, Track
from src.database.repositories.subject_repository import SubjectRepository


class TrackRepository:
    """Database operations for pedestrian tracks."""

    def __init__(self, session: Session):
        self.session = session

    def _require_active_target(self, subject_id: int | None) -> None:
        if subject_id is not None:
            subject = SubjectRepository(self.session).lock_subject(subject_id)
            if subject is not None and not subject.is_active:
                raise ValueError("Cannot assign a track to an archived subject.")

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
        self._require_active_target(subject_id)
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
        # Full assignment rules remain Phase 10.3.
        if track.subject_id != subject_id:
            if not track.is_active:
                raise ValueError("Cannot change the subject of an archived track.")
            if track.revision == 2**63 - 1:
                raise ValueError("Track revision limit reached.")
            self._require_active_target(subject_id)
            track.subject_id = subject_id
            track.revision += 1
            self.session.flush()

        return track

    def delete(self, track_id: int) -> bool:
        """Legacy deletion for unlinked, unreferenced tracks; prefer archive."""
        track = self.lock_track(track_id)

        if track is None:
            return False

        if track.subject_id is not None or self.session.scalar(
            select(BehaviouralEvent.id).where(BehaviouralEvent.track_id == track_id).limit(1)
        ) is not None:
            raise ValueError("Cannot delete a linked or referenced track; archive instead.")
        self.session.delete(track)
        self.session.flush()

        return True
