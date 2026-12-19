
from uuid import uuid4

import pytest
from sqlalchemy import select

from src.database.session import session_scope
from src.database.connection import SessionLocal
from src.database.models import Project
from src.database.repositories import ProjectRepository


def test_session_scope_commits_successful_transaction():
    project_name = f"UBAAS Commit Test {uuid4()}"

    try:
        with session_scope() as session:
            repository = ProjectRepository(session)

            project = repository.create(
                name=project_name
            )

            project_id = project.id

        # Verify using a separate database session.
        with SessionLocal() as verification_session:
            saved_project = verification_session.get(
                Project,
                project_id,
            )

            assert saved_project is not None
            assert saved_project.name == project_name

    finally:
        # Clean up the committed test record.
        with SessionLocal() as cleanup_session:
            project = cleanup_session.scalar(
                select(Project).where(
                    Project.name == project_name
                )
            )

            if project is not None:
                cleanup_session.delete(project)
                cleanup_session.commit()


def test_session_scope_rolls_back_failed_transaction():
    project_name = f"UBAAS Rollback Test {uuid4()}"

    with pytest.raises(RuntimeError):
        with session_scope() as session:
            repository = ProjectRepository(session)

            repository.create(
                name=project_name
            )

            raise RuntimeError("Simulated failure")

    # The project must not exist after rollback.
    with SessionLocal() as verification_session:
        saved_project = verification_session.scalar(
            select(Project).where(
                Project.name == project_name
            )
        )

        assert saved_project is None
