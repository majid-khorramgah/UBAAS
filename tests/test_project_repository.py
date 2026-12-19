
from src.database.connection import SessionLocal
from src.database.models import Project
from src.database.repositories.project_repository import ProjectRepository


def test_project_repository_create_and_read():
    session = SessionLocal()

    try:
        repository = ProjectRepository(session)

        project = repository.create(
            name="UBAAS Repository Test",
            description="Temporary integration test",
            city="Qom",
            country="Iran",
        )

        project_id = project.id

        assert project_id is not None
        assert project.name == "UBAAS Repository Test"

        retrieved_project = repository.get_by_id(project_id)

        assert retrieved_project is not None
        assert retrieved_project.id == project_id
        assert retrieved_project.city == "Qom"

        all_projects = repository.get_all()

        assert any(
            item.id == project_id
            for item in all_projects
        )

    finally:
        # The test must not leave data in the database.
        session.rollback()
        session.close()
