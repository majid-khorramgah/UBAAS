
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from src.database.models import BehaviouralEvent, EventSubject, Subject, Track, TrackAssignmentDecision


class SubjectRepository:
    """Database operations for research subjects."""

    def __init__(self, session: Session):
        self.session = session

    def create(
        self,
        project_id: int,
        subject_code: str,
        notes: str | None = None,
    ) -> Subject:
        subject = Subject(
            project_id=project_id,
            subject_code=subject_code,
            notes=notes,
        )

        self.session.add(subject)
        self.session.flush()

        return subject

    def get_by_id(self, subject_id: int) -> Subject | None:
        statement = select(Subject).where(
            Subject.id == subject_id
        )

        return self.session.scalar(statement)

    def get_by_code(
        self,
        project_id: int,
        subject_code: str,
    ) -> Subject | None:
        statement = select(Subject).where(
            Subject.project_id == project_id,
            Subject.subject_code == subject_code,
        )

        return self.session.scalar(statement)

    def get_by_project(self, project_id: int) -> list[Subject]:
        statement = (
            select(Subject)
            .where(Subject.project_id == project_id)
            .order_by(Subject.subject_code)
        )

        return list(self.session.scalars(statement).all())

    def get_scoped(self, project_id: int, subject_id: int) -> Subject | None:
        return self.session.scalar(select(Subject).where(
            Subject.project_id == project_id, Subject.id == subject_id
        ))

    def lock_subject(
        self, subject_id: int, *, project_id: int | None = None,
    ) -> Subject | None:
        """Serialize lifecycle mutations and new use of this subject."""
        statement = select(Subject).where(Subject.id == subject_id)
        if project_id is not None:
            statement = statement.where(Subject.project_id == project_id)
        return self.session.scalar(
            statement.with_for_update().execution_options(populate_existing=True)
        )

    def list_page(
        self, project_id: int, *, is_active: bool | None,
        after_id: int, limit: int,
    ) -> list[Subject]:
        statement = select(Subject).where(
            Subject.project_id == project_id, Subject.id > after_id
        )
        if is_active is not None:
            statement = statement.where(Subject.is_active == is_active)
        return list(self.session.scalars(
            statement.order_by(Subject.id).limit(limit)
        ))

    def delete(self, subject_id: int) -> bool:
        """Legacy deletion for unreferenced subjects only; prefer archive."""
        subject = self.lock_subject(subject_id)

        if subject is None:
            return False

        # Avoid the legacy FK SET NULL behavior erasing research relationships.
        for model in (Track, BehaviouralEvent):
            if self.session.scalar(select(model.id).where(
                    model.subject_id == subject_id).limit(1)) is not None:
                raise ValueError("Cannot delete a referenced subject; archive instead.")
        if self.session.scalar(select(EventSubject.event_id).where(
                EventSubject.subject_id == subject_id).limit(1)) is not None:
            raise ValueError("Cannot delete a participant with shared events; archive instead.")
        if self.session.scalar(select(TrackAssignmentDecision.id).where(or_(
                TrackAssignmentDecision.previous_subject_id == subject_id,
                TrackAssignmentDecision.new_subject_id == subject_id,
        )).limit(1)) is not None:
            raise ValueError("Cannot delete a subject with assignment history; archive instead.")
        self.session.delete(subject)
        self.session.flush()

        return True
