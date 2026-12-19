
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.database.models import BehaviouralEvent


class BehaviouralEventRepository:
    """Database operations for behavioural events."""

    def __init__(self, session: Session):
        self.session = session

    def create(
        self,
        project_id: int,
        video_id: int,
        behaviour_category_id: int,
        start_time: float,
        end_time: float,
        segment_id: int | None = None,
        subject_id: int | None = None,
        track_id: int | None = None,
        confidence: float | None = None,
        validation_status: str = "pending",
        notes: str | None = None,
    ) -> BehaviouralEvent:

        event = BehaviouralEvent(
            project_id=project_id,
            video_id=video_id,
            behaviour_category_id=behaviour_category_id,
            start_time=start_time,
            end_time=end_time,
            segment_id=segment_id,
            subject_id=subject_id,
            track_id=track_id,
            confidence=confidence,
            validation_status=validation_status,
            notes=notes,
        )

        self.session.add(event)
        self.session.flush()

        return event

    def get_by_id(
        self,
        event_id: int,
    ) -> BehaviouralEvent | None:

        statement = select(BehaviouralEvent).where(
            BehaviouralEvent.id == event_id
        )

        return self.session.scalar(statement)

    def get_by_video(
        self,
        video_id: int,
    ) -> list[BehaviouralEvent]:

        statement = (
            select(BehaviouralEvent)
            .where(BehaviouralEvent.video_id == video_id)
            .order_by(BehaviouralEvent.start_time)
        )

        return list(self.session.scalars(statement).all())

    def get_by_subject(
        self,
        subject_id: int,
    ) -> list[BehaviouralEvent]:

        statement = (
            select(BehaviouralEvent)
            .where(BehaviouralEvent.subject_id == subject_id)
            .order_by(BehaviouralEvent.start_time)
        )

        return list(self.session.scalars(statement).all())

    def get_by_status(
        self,
        project_id: int,
        validation_status: str,
    ) -> list[BehaviouralEvent]:

        statement = (
            select(BehaviouralEvent)
            .where(
                BehaviouralEvent.project_id == project_id,
                BehaviouralEvent.validation_status == validation_status,
            )
            .order_by(BehaviouralEvent.start_time)
        )

        return list(self.session.scalars(statement).all())

    def update(
        self,
        event_id: int,
        **fields,
    ) -> BehaviouralEvent | None:

        allowed_fields = {
            "behaviour_category_id",
            "start_time",
            "end_time",
            "segment_id",
            "subject_id",
            "track_id",
            "confidence",
            "validation_status",
            "notes",
        }

        event = self.get_by_id(event_id)

        if event is None:
            return None

        for field, value in fields.items():
            if field not in allowed_fields:
                raise ValueError(
                    f"Field '{field}' cannot be updated."
                )

            setattr(event, field, value)

        self.session.flush()

        return event

    def delete(self, event_id: int) -> bool:

        event = self.get_by_id(event_id)

        if event is None:
            return False

        self.session.delete(event)
        self.session.flush()

        return True
