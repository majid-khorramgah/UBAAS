
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.database.models import Project


class ProjectRepository:
    """
    Handles database operations related to projects.
    """

    def __init__(self, session: Session):
        self.session = session

    def create(
        self,
        name: str,
        description: str | None = None,
        city: str | None = None,
        country: str | None = None,
    ) -> Project:
        project = Project(
            name=name,
            description=description,
            city=city,
            country=country,
        )

        self.session.add(project)
        self.session.flush()

        return project

    def get_by_id(self, project_id: int) -> Project | None:
        statement = select(Project).where(
            Project.id == project_id
        )

        return self.session.scalar(statement)

    def get_all(self) -> list[Project]:
        statement = select(Project).order_by(Project.name)

        return list(self.session.scalars(statement).all())
