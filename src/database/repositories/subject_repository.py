
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.database.models import Subject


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

    def delete(self, subject_id: int) -> bool:
        subject = self.get_by_id(subject_id)

        if subject is None:
            return False

        self.session.delete(subject)
        self.session.flush()

        return True
