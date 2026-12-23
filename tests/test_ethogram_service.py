"""PostgreSQL integration tests; all writes rolled back."""
from dataclasses import replace
import pytest
from src.annotation.ethogram import EthogramDefinition
from src.database.connection import SessionLocal
from src.database.repositories import ProjectRepository, VideoRepository
from src.services.ethogram_service import EthogramService
from src.services.annotation_service import AnnotationService


@pytest.fixture
def setup():
    with SessionLocal() as session:
        try:
            project = ProjectRepository(session).create(name='Ethogram integration')
            yield session, project.id, EthogramService(session)
        finally:
            session.rollback()


def definition():
    return EthogramDefinition('WALK', 'Walking', 'Visible steps', 'MOVEMENT', 'BODY_STATE', shortcut='W')


def test_edit_and_snapshot(setup):
    session, pid, service = setup
    row = service.create(pid, definition())
    video = VideoRepository(session).create(project_id=pid, filename='test.mp4', file_path='test.mp4', duration=30, width=320, height=240, fps=25)
    annotation = AnnotationService(session)
    event = annotation.create_event(video.id, row.id, 0, 10)
    phone = service.create(pid, replace(definition(), code='PHONE', dimension='ACTIVITY', exclusive_group=None, shortcut='P'))
    concurrent = annotation.create_event(video.id, phone.id, 5, 15)
    assert concurrent.id != event.id
    service.edit(pid, row.id, replace(definition(), definition='New definition'), expected_version=1)
    session.expire_all()
    assert event.ethogram_snapshot['definition'] == 'Visible steps'
    assert event.ethogram_snapshot['definition_version'] == 1
    assert row.definition_version == 2
    new_event = annotation.create_event(video.id, row.id, 15, 20)
    assert new_event.ethogram_snapshot['definition_version'] == 2


def test_shortcut_and_archive(setup):
    _, pid, service = setup
    row = service.create(pid, definition())
    with pytest.raises(ValueError, match='Shortcut'):
        service.create(pid, replace(definition(), code='RUN'))
    service.edit(pid, row.id, replace(definition(), is_active=False), expected_version=1)
    service.create(pid, replace(definition(), code='RUN'))
    assert len(service.list(pid, active_only=True)) == 1
    with pytest.raises(ValueError, match='Shortcut'):
        service.edit(pid, row.id, definition(), expected_version=2)


def test_scope_and_stale(setup):
    session, pid, service = setup
    row = service.create(pid, definition())
    other = ProjectRepository(session).create(name='Other ethogram project')
    with pytest.raises(ValueError, match='outside project'):
        service.edit(other.id, row.id, definition(), expected_version=1)
    with pytest.raises(ValueError, match='Stale'):
        service.edit(pid, row.id, definition(), expected_version=0)
    with pytest.raises(ValueError, match='immutable'):
        service.edit(pid, row.id, replace(definition(), code='RUN'), expected_version=1)
