
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.database.models import Track


class TrackRepository:
    """Database operations for pedestrian tracks."""

    def __init__(self, session: Session):
        self.session = session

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

    def assign_subject(
        self,
        track_id: int,
        subject_id: int | None,
    ) -> Track | None:
        track = self.get_by_id(track_id)

        if track is None:
            return None

        track.subject_id = subject_id
        self.session.flush()

        return track

    def delete(self, track_id: int) -> bool:
        track = self.get_by_id(track_id)

        if track is None:
            return False

        self.session.delete(track)
        self.session.flush()

        return True
