"""Real PostgreSQL integration, including database-level integrity."""
from dataclasses import replace
from datetime import datetime, timezone

import pytest
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.exc import IntegrityError

from src.annotation import BehaviourEventDraft, MultiSubjectEventDraft, ValidationStatus, overlaps
from src.database.connection import SessionLocal
from src.database.models import BehaviouralEvent, EventSubject, Project, Subject
from src.database.repositories import (
    BehaviouralEventRepository, BehaviourCategoryRepository, ProjectRepository,
    SubjectRepository, VideoRepository,
)
from src.services import AnnotationService, BehaviourDomainService, MultiSubjectEventService
from src.services.exceptions import EntityNotFoundError, InvalidAnnotationError
from test_annotation_service import create_test_data


@pytest.fixture
def setup():
    with SessionLocal() as session:
        try:
            project, video, subject, track, category = create_test_data(session)
            other = SubjectRepository(session).create(project.id, "S002")
            third = SubjectRepository(session).create(project.id, "S003")
            social = BehaviourCategoryRepository(session).create(project.id, "SOCIAL", "Social")
            draft = BehaviourEventDraft.interval(project.id, video.id, social.id, 5, 15)
            yield session, draft, subject, other, third, track, category
        finally:
            session.rollback()


def _create(data, *, ids=None, draft=None):
    session, base, a, b, *_ = data
    return MultiSubjectEventService(session).submit(
        MultiSubjectEventDraft(draft or base, ids if ids is not None else (a.id, b.id)))


def _events(session, video_id):
    return session.scalar(select(func.count()).select_from(BehaviouralEvent).where(
        BehaviouralEvent.video_id == video_id))


def _assert_constraints(session):
    session.execute(text("SET CONSTRAINTS ALL IMMEDIATE"))
    session.execute(text("SET CONSTRAINTS ALL DEFERRED"))


def test_one_event_many_subjects_and_round_trip(setup):
    session, draft, a, b, c, *_ = setup
    result = _create(setup, ids=(c.id, a.id, b.id))
    assert result.event.status is ValidationStatus.PENDING
    assert result.event.draft == draft
    assert result.participant_ids == tuple(sorted((a.id, b.id, c.id)))
    assert not result.eligible_for_training
    _assert_constraints(session)
    session.expire_all()
    row = session.get(BehaviouralEvent, result.event_id)
    assert row.is_multi_subject and row.subject_id is None and row.track_id is None
    assert row.ethogram_snapshot["code"] == "SOCIAL"
    assert _events(session, draft.video_id) == 1
    assert MultiSubjectEventService(session).get(draft.project_id, draft.video_id, result.event_id) == result


def test_subject_query_returns_one_shared_event_for_each(setup):
    session, draft, a, b, c, *_ = setup
    result = _create(setup)
    repository = BehaviouralEventRepository(session)
    for participant in (a, b):
        assert [row.id for row in repository.get_by_subject(participant.id)] == [result.event_id]
        assert MultiSubjectEventService(session).list_for_subject(
            draft.project_id, draft.video_id, participant.id) == (result,)
    assert repository.get_by_subject(c.id) == []
    assert not MultiSubjectEventService(session).list_for_subject(draft.project_id, draft.video_id, c.id)


def test_independent_simultaneous_and_sequential_events(setup):
    session, draft, a, b, c, track, walk = setup
    shared = _create(setup)
    solo = BehaviourDomainService(session).submit(BehaviourEventDraft.interval(
        draft.project_id, draft.video_id, walk.id, 8, 12, subject_id=a.id, track_id=track.id))
    later = _create(setup, ids=(a.id, c.id), draft=replace(draft, start_time=20, end_time=30))
    instant = _create(setup, draft=replace(draft, start_time=10, end_time=10))
    assert overlaps(shared.event.draft, solo.draft)
    assert not overlaps(shared.event.draft, later.event.draft)
    assert _events(session, draft.video_id) == 4
    repository = BehaviouralEventRepository(session)
    assert [row.id for row in repository.get_by_subject(a.id)] == [
        shared.event_id, solo.event_id, instant.event_id, later.event_id]
    assert [row.id for row in repository.get_by_subject(b.id)] == [shared.event_id, instant.event_id]
    assert MultiSubjectEventService(session).list_for_subject(
        draft.project_id, draft.video_id, a.id) == (shared, instant, later)
    assert session.get(BehaviouralEvent, solo.event_id).is_multi_subject is False


def test_review_changes_status_not_membership(setup):
    session, draft, a, b, *_ = setup
    shared = _create(setup)
    AnnotationService(session).review_event(shared.event_id, "approved", "Observed interaction")
    reloaded = MultiSubjectEventService(session).get(draft.project_id, draft.video_id, shared.event_id)
    assert reloaded.event.status is ValidationStatus.APPROVED
    assert reloaded.eligible_for_training
    assert reloaded.participant_ids == shared.participant_ids
    assert reloaded.event.draft.notes == "Observed interaction"
    assert len(AnnotationService(session).get_approved_events(draft.project_id)) == 1


@pytest.mark.parametrize("kind", ["missing", "foreign", "archived"])
def test_invalid_participant_does_not_create_event(setup, kind):
    session, draft, a, b, c, *_ = setup
    if kind == "missing":
        bad = 2**31 - 1
    elif kind == "foreign":
        other = ProjectRepository(session).create("Other membership project")
        bad = SubjectRepository(session).create(other.id, "S001").id
    else:
        c.is_active = False
        c.archived_at = datetime.now(timezone.utc)
        c.archive_reason = "Archived during study"
        session.flush()
        bad = c.id
    error = InvalidAnnotationError if kind == "archived" else EntityNotFoundError
    with pytest.raises(error):
        _create(setup, ids=(a.id, b.id, bad))
    assert _events(session, draft.video_id) == 0


@pytest.mark.parametrize("kind", ["project", "video", "time", "category", "segment"])
def test_reuses_annotation_validation(setup, kind):
    session, draft, *_ = setup
    if kind == "project":
        other = ProjectRepository(session).create("Other")
        invalid = replace(draft, project_id=other.id)
    elif kind == "video":
        invalid = replace(draft, video_id=2**31 - 1)
    elif kind == "time":
        invalid = replace(draft, end_time=121)
    elif kind == "category":
        invalid = replace(draft, behaviour_category_id=2**31 - 1)
    else:
        invalid = replace(draft, segment_id=2**31 - 1)
    with pytest.raises((EntityNotFoundError, InvalidAnnotationError)):
        _create(setup, draft=invalid)
    assert _events(session, draft.video_id) == 0


def test_savepoint_rolls_back_parent_when_link_write_fails(setup, monkeypatch):
    session, draft, *_ = setup
    original = session.add_all
    def fail(_):
        raise RuntimeError("Injected link write error")
    monkeypatch.setattr(session, "add_all", fail)
    with pytest.raises(RuntimeError, match="Injected"):
        _create(setup)
    assert _events(session, draft.video_id) == 0
    monkeypatch.setattr(session, "add_all", original)
    assert _create(setup).event_id > 0
    _assert_constraints(session)


def test_get_is_scoped_and_excludes_ordinary_events(setup):
    session, draft, *_ = setup
    shared = _create(setup)
    ordinary = BehaviourDomainService(session).submit(draft)
    for pid, vid, eid in [(draft.project_id, draft.video_id, ordinary.event_id),
                          (draft.project_id, draft.video_id + 1, shared.event_id),
                          (draft.project_id + 1, draft.video_id, shared.event_id)]:
        with pytest.raises(EntityNotFoundError):
            MultiSubjectEventService(session).get(pid, vid, eid)


def test_archive_retains_history_and_blocks_new_use(setup):
    session, draft, a, b, *_ = setup
    shared = _create(setup)
    # An archived participant retains its historical association.
    b.is_active = False
    b.archived_at = datetime.now(timezone.utc)
    b.archive_reason = "Archived"
    session.flush()
    assert MultiSubjectEventService(session).get(draft.project_id, draft.video_id, shared.event_id) == shared
    with pytest.raises(InvalidAnnotationError):
        _create(setup)
    with pytest.raises(ValueError, match="archive instead"):
        SubjectRepository(session).delete(b.id)
    _assert_constraints(session)


@pytest.mark.parametrize("fields", [{"subject_id": 1}, {"track_id": 1}, {"start_time": 6},
                                     {"end_time": 16}, {"confidence": 0.9}])
def test_legacy_update_cannot_rewrite_group_evidence(setup, fields):
    session, draft, *_ = setup
    shared = _create(setup)
    with pytest.raises(ValueError, match="group-aware"):
        BehaviouralEventRepository(session).update(shared.event_id, **fields)
    assert MultiSubjectEventService(session).get(draft.project_id, draft.video_id, shared.event_id) == shared


def test_event_delete_cascades_membership(setup):
    session, draft, a, b, *_ = setup
    shared = _create(setup)
    assert BehaviouralEventRepository(session).delete(shared.event_id)
    assert session.scalar(select(func.count()).select_from(EventSubject).where(
        EventSubject.event_id == shared.event_id)) == 0
    _assert_constraints(session)


def test_direct_sql_invalid_cardinality_rejected(setup):
    session, draft, a, b, *_ = setup
    shared = _create(setup)
    with pytest.raises(IntegrityError, match="Invalid event membership"):
        with session.begin_nested():
            session.execute(delete(EventSubject).where(
                EventSubject.event_id == shared.event_id, EventSubject.subject_id == a.id))
            _assert_constraints(session)
    assert MultiSubjectEventService(session).get(draft.project_id, draft.video_id, shared.event_id) == shared


def test_direct_sql_single_event_cannot_get_memberships(setup):
    session, draft, a, b, *_ = setup
    ordinary = BehaviourDomainService(session).submit(draft)
    with pytest.raises(IntegrityError, match="Invalid event membership"):
        with session.begin_nested():
            session.add_all([EventSubject(event_id=ordinary.event_id, subject_id=s.id,
                                          project_id=draft.project_id) for s in (a, b)])
            session.flush()
            _assert_constraints(session)


def test_direct_sql_empty_group_rejected(setup):
    session, draft, *_ = setup
    ordinary = BehaviourDomainService(session).submit(draft)
    with pytest.raises(IntegrityError, match="Invalid event membership"):
        with session.begin_nested():
            session.execute(update(BehaviouralEvent).where(BehaviouralEvent.id == ordinary.event_id)
                            .values(is_multi_subject=True))
            _assert_constraints(session)


def test_direct_sql_primary_subject_rejected(setup):
    session, _, a, *_ = setup
    shared = _create(setup)
    with pytest.raises(IntegrityError, match="ck_event_multi_subject_no_primary"):
        with session.begin_nested():
            session.execute(update(BehaviouralEvent).where(BehaviouralEvent.id == shared.event_id)
                            .values(subject_id=a.id))


def test_direct_sql_duplicate_rejected(setup):
    session, draft, a, *_ = setup
    shared = _create(setup)
    with pytest.raises(IntegrityError):
        with session.begin_nested():
            session.execute(text("INSERT INTO event_subjects (event_id, subject_id, project_id) VALUES (:e,:s,:p)"),
                            {"e": shared.event_id, "s": a.id, "p": draft.project_id})


def test_direct_sql_cross_project_rejected(setup):
    session, draft, *_ = setup
    shared = _create(setup)
    other = ProjectRepository(session).create("Foreign")
    foreign = SubjectRepository(session).create(other.id, "S001")
    with pytest.raises(IntegrityError, match="fk_event_subject_subject_project"):
        with session.begin_nested():
            session.add(EventSubject(event_id=shared.event_id, subject_id=foreign.id,
                                     project_id=draft.project_id))
            session.flush()
            _assert_constraints(session)


def test_direct_sql_subject_delete_rejected(setup):
    session, draft, a, b, *_ = setup
    _create(setup)
    with pytest.raises(IntegrityError, match="fk_event_subject_subject_project"):
        with session.begin_nested():
            session.execute(delete(Subject).where(Subject.id == b.id))
            _assert_constraints(session)


def test_project_delete_cascades_shared_membership(setup):
    session, draft, *_ = setup
    shared = _create(setup)
    session.execute(delete(Project).where(Project.id == draft.project_id))
    _assert_constraints(session)
    assert not session.scalar(select(EventSubject.event_id).where(EventSubject.event_id == shared.event_id))


def test_real_commit_and_reload():
    # Separate committed transaction, with explicit cleanup in finally.
    project_id = None
    with SessionLocal() as session:
        try:
            project, video, subject, track, category = create_test_data(session)
            other = SubjectRepository(session).create(project.id, "S002")
            draft = BehaviourEventDraft.interval(project.id, video.id, category.id, 1, 3)
            snapshot = MultiSubjectEventService(session).submit(MultiSubjectEventDraft(
                draft, (subject.id, other.id)))
            project_id = project.id
            session.commit()
            with SessionLocal() as reader:
                assert MultiSubjectEventService(reader).get(project_id, video.id, snapshot.event_id) == snapshot
        finally:
            session.rollback()
            if project_id is not None:
                session.execute(delete(Project).where(Project.id == project_id))
                session.commit()


def test_video_listing_preserves_scope_membership_and_order(setup):
    session, draft, a, b, c, *_ = setup
    late = _create(setup, draft=replace(draft, start_time=20, end_time=30))
    early = _create(setup, ids=(a.id, c.id))
    another = _create(setup, ids=(b.id, c.id))
    BehaviourDomainService(session).submit(draft)
    other_video = VideoRepository(session).create(
        project_id=draft.project_id, filename="second.mp4", file_path="second.mp4",
        duration=120, width=320, height=240, fps=30)
    elsewhere = _create(setup, draft=replace(draft, video_id=other_video.id))
    service = MultiSubjectEventService(session)
    assert service.list_for_video(draft.project_id, draft.video_id) == (early, another, late)
    assert service.list_for_video(draft.project_id, other_video.id) == (elsewhere,)
    assert service.list_for_video(draft.project_id + 1, draft.video_id) == ()


def test_populated_downgrade_is_refused(setup):

    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy.exc import DBAPIError

    session, draft, *_ = setup
    shared = _create(setup)
    # The installed alembic package is not the project's migration directory.
    from importlib.util import spec_from_file_location, module_from_spec
    from pathlib import Path
    path = Path(__file__).resolve().parents[1] / "alembic/versions/1240a1e00001_add_multi_subject_events.py"
    spec = spec_from_file_location("ubaas_phase_124_migration", path)
    migration = module_from_spec(spec)
    spec.loader.exec_module(migration)
    with pytest.raises(DBAPIError, match="Multi-subject history prevents downgrade"):
        with session.begin_nested():
            with Operations.context(MigrationContext.configure(session.connection())):
                migration.downgrade()
    assert MultiSubjectEventService(session).get(draft.project_id, draft.video_id, shared.event_id) == shared
