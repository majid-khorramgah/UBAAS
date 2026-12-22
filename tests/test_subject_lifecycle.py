"""PostgreSQL-backed acceptance of project-scoped research subject lifecycle."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import FrozenInstanceError
from datetime import datetime, timezone
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import delete, inspect, select, update
from sqlalchemy.exc import IntegrityError

from src.database.connection import SessionLocal, engine
from src.database.models import BehaviouralEvent, Project, Subject, Track
from src.database.repositories import (
    BehaviourCategoryRepository, SubjectRepository, TrackRepository, VideoRepository,
)
from src.services import (
    AnnotationService, DuplicateSubjectCodeError, EntityNotFoundError,
    InvalidAnnotationError, SubjectRevisionConflict, SubjectService,
    SubjectSnapshot, SubjectStateError, ValidationError,
)


@pytest.fixture
def projects():
    with SessionLocal.begin() as session:
        rows = [Project(name=f"subject lifecycle {uuid4()}") for _ in range(2)]
        session.add_all(rows)
        session.flush()
        ids = tuple(row.id for row in rows)
    try:
        yield ids
    finally:
        with SessionLocal.begin() as session:
            session.execute(delete(Project).where(Project.id.in_(ids)))


@pytest.fixture
def service():
    return SubjectService(SessionLocal)


def create(service, projects, code="S001", **kwargs):
    return service.create(projects[0], code, **kwargs)


def test_schema_and_server_defaults(projects):
    columns = {c["name"]: c for c in inspect(engine).get_columns("subjects")}
    assert {"is_active", "revision", "archived_at", "archive_reason"} <= columns.keys()
    assert not columns["is_active"]["nullable"] and not columns["revision"]["nullable"]
    assert {"ck_subject_revision_positive", "ck_subject_archive_state"} <= {
        c["name"] for c in inspect(engine).get_check_constraints("subjects")}
    with SessionLocal.begin() as session:
        # Old low-level APIs need not supply any new lifecycle fields.
        row = SubjectRepository(session).create(projects[0], "legacy subject")
        assert row.is_active is True and row.revision == 1
        assert row.archived_at is row.archive_reason is None
        sid = row.id
    read = SubjectService(SessionLocal).get(projects[0], sid)
    assert read.subject_code == "legacy subject"
    # Reading and updating legacy notes does not silently rewrite old codes.
    assert SubjectService(SessionLocal).update(projects[0], sid, expected_revision=1,
                                               notes="legacy note").subject_code == "legacy subject"


def test_create_snapshot_and_restart(service, projects):
    result = create(service, projects, " S-001 ", notes="یادداشت پژوهشی")
    assert isinstance(result, SubjectSnapshot)
    assert result.project_id == projects[0] and result.subject_code == "S-001"
    assert result.is_active and result.revision == 1
    assert result.notes == "یادداشت پژوهشی"
    assert result.created_at.tzinfo is not None and result.updated_at.tzinfo is not None
    assert result.archived_at is result.archive_reason is None
    with pytest.raises(FrozenInstanceError):
        result.notes = "changed"
    assert SubjectService(SessionLocal).get(projects[0], result.subject_id) == result


def test_same_code_allowed_in_different_projects(service, projects):
    a = create(service, projects)
    b = service.create(projects[1], a.subject_code)
    assert a.subject_id != b.subject_id
    assert service.list_subjects(projects[0]) == (a,)
    assert service.list_subjects(projects[1]) == (b,)


def test_duplicate_create_rollback_and_case_sensitivity(service, projects):
    a = create(service, projects)
    with pytest.raises(DuplicateSubjectCodeError):
        create(service, projects, " S001 ")
    b = create(service, projects, "s001")
    assert service.list_subjects(projects[0]) == (a, b)


def test_update_rename_clear_notes_and_revision(service, projects):
    a = create(service, projects, notes="original")
    b = service.update(a.project_id, a.subject_id, expected_revision=a.revision,
                       subject_code="S-renamed")
    assert b.subject_id == a.subject_id and b.project_id == a.project_id
    assert b.created_at == a.created_at and b.revision == 2
    assert b.subject_code == "S-renamed" and b.notes == "original"
    c = service.update(b.project_id, b.subject_id, expected_revision=2, notes=None)
    assert c.notes is None and c.revision == 3
    assert service.get(c.project_id, c.subject_id) == c


def test_noop_preserves_revision_and_timestamp(service, projects):
    a = create(service, projects, notes="note")
    assert service.update(a.project_id, a.subject_id, expected_revision=1) == a
    assert service.update(a.project_id, a.subject_id, expected_revision=1,
                          subject_code=" S001 ", notes="note") == a


def test_duplicate_rename_is_atomic(service, projects):
    a = create(service, projects, "A", notes="before")
    b = create(service, projects, "B")
    with pytest.raises(DuplicateSubjectCodeError):
        service.update(a.project_id, a.subject_id, expected_revision=1,
                       subject_code=b.subject_code, notes="must not persist")
    assert service.get(a.project_id, a.subject_id) == a
    assert service.get(b.project_id, b.subject_id) == b


def test_archive_filters_reserves_code_restore(service, projects):
    a = create(service, projects)
    archived = service.archive(a.project_id, a.subject_id,
                               expected_revision=a.revision, reason="  duplicate review  ")
    assert not archived.is_active and archived.revision == 2
    assert archived.archived_at.tzinfo is not None
    assert archived.archive_reason == "duplicate review"
    assert archived.subject_id == a.subject_id
    assert service.list_subjects(a.project_id) == ()
    assert service.list_subjects(a.project_id, status="archived") == (archived,)
    assert service.list_subjects(a.project_id, status="all") == (archived,)
    with pytest.raises(DuplicateSubjectCodeError):
        create(service, projects, a.subject_code)
    restored = service.restore(a.project_id, a.subject_id, expected_revision=2)
    assert restored.is_active and restored.revision == 3
    assert restored.archived_at is restored.archive_reason is None
    assert restored.subject_id == a.subject_id and restored.created_at == a.created_at
    assert service.list_subjects(a.project_id) == (restored,)


def test_invalid_transitions_preserve_state(service, projects):
    a = create(service, projects)
    with pytest.raises(SubjectStateError):
        service.restore(a.project_id, a.subject_id, expected_revision=1)
    b = service.archive(a.project_id, a.subject_id, expected_revision=1, reason="inactive")
    with pytest.raises(SubjectStateError):
        service.archive(b.project_id, b.subject_id, expected_revision=2, reason="again")
    with pytest.raises(SubjectStateError):
        service.update(b.project_id, b.subject_id, expected_revision=2, notes="blocked")
    assert service.get(b.project_id, b.subject_id) == b


@pytest.mark.parametrize("operation", ["update", "archive", "restore"])
def test_stale_revision_rejected(service, projects, operation):
    a = create(service, projects)
    b = service.update(a.project_id, a.subject_id, expected_revision=1, notes="new")
    if operation == "restore":
        b = service.archive(a.project_id, a.subject_id, expected_revision=2, reason="inactive")
    args = dict(expected_revision=1)
    if operation == "archive":
        args["reason"] = "stale"
    with pytest.raises(SubjectRevisionConflict):
        getattr(service, operation)(a.project_id, a.subject_id, **args)
    assert service.get(a.project_id, a.subject_id) == b


@pytest.mark.parametrize("operation", ["get", "update", "archive", "restore"])
def test_cross_project_id_not_exposed(service, projects, operation):
    a = create(service, projects)
    kwargs = {} if operation == "get" else dict(expected_revision=1)
    if operation == "archive":
        kwargs["reason"] = "not allowed"
    with pytest.raises(EntityNotFoundError):
        getattr(service, operation)(projects[1], a.subject_id, **kwargs)
    assert service.get(a.project_id, a.subject_id) == a


def test_project_not_found(service, projects):
    with pytest.raises(EntityNotFoundError):
        service.create(2**31-1, "missing")
    with pytest.raises(EntityNotFoundError):
        service.list_subjects(2**31-1)
    with pytest.raises(EntityNotFoundError):
        service.get(projects[0], 2**31-1)


def test_pagination_and_filters(service, projects):
    subjects = [create(service, projects, f"S{i}") for i in range(5)]
    archived = service.archive(projects[0], subjects[2].subject_id,
                               expected_revision=1, reason="filter")
    first = service.list_subjects(projects[0], limit=2)
    second = service.list_subjects(projects[0], limit=2, after_id=first[-1].subject_id)
    assert first+second == tuple(subjects[:2]+subjects[3:])
    assert service.list_subjects(projects[0], after_id=second[-1].subject_id) == ()
    assert service.list_subjects(projects[0], status="archived") == (archived,)
    assert len(service.list_subjects(projects[0], status="all")) == 5


@pytest.mark.parametrize("bad", ["", " ", "a b", "/foo", ".hidden", "فارسی", "a"*51, 1, True, None, "x\x00"])
def test_invalid_code(service, projects, bad):
    with pytest.raises(ValidationError):
        create(service, projects, bad)
    assert service.list_subjects(projects[0], status="all") == ()


@pytest.mark.parametrize("bad", [0, -1, True, "1", None, 2**31])
def test_invalid_project_id(service, bad):
    with pytest.raises(ValidationError):
        service.create(bad, "S1")


@pytest.mark.parametrize("bad", [123, True, "a"*10001, "a\x00", "\ud800"])
def test_invalid_notes(service, projects, bad):
    with pytest.raises(ValidationError):
        create(service, projects, notes=bad)
    a = create(service, projects)
    with pytest.raises(ValidationError):
        service.update(a.project_id, a.subject_id, expected_revision=1, notes=bad)
    assert service.get(a.project_id, a.subject_id) == a


@pytest.mark.parametrize("bad", ["", "  ", "a"*501, 123, None, "a\x00", "\udfff"])
def test_invalid_archive_reason(service, projects, bad):
    a = create(service, projects)
    with pytest.raises(ValidationError):
        service.archive(a.project_id, a.subject_id, expected_revision=1, reason=bad)
    assert service.get(a.project_id, a.subject_id) == a


@pytest.mark.parametrize("kwargs", [{"limit": 0}, {"limit": 1001}, {"limit": True},
                                     {"after_id": -1}, {"after_id": False}, {"status": None},
                                     {"status": "invalid"}])
def test_invalid_pagination(service, projects, kwargs):
    with pytest.raises(ValidationError):
        service.list_subjects(projects[0], **kwargs)


@pytest.mark.parametrize("bad", [0, -1, True, None, "1", 2**63])
def test_invalid_expected_revision(service, projects, bad):
    a = create(service, projects)
    with pytest.raises(ValidationError):
        service.update(a.project_id, a.subject_id, expected_revision=bad, notes="bad")


@pytest.mark.parametrize("values", [
    dict(revision=0),
    dict(is_active=False),
    dict(archive_reason="reason"),
    dict(archived_at=datetime.now(timezone.utc)),
    dict(is_active=False, archived_at=datetime.now(timezone.utc), archive_reason="   "),
])
def test_database_rejects_inconsistent_state(service, projects, values):
    a = create(service, projects)
    with pytest.raises(IntegrityError):
        with SessionLocal.begin() as session:
            session.execute(update(Subject).where(Subject.id==a.subject_id).values(**values))
    assert service.get(a.project_id, a.subject_id) == a


def link_research_evidence(project, subject):
    with SessionLocal.begin() as session:
        video = VideoRepository(session).create(project_id=project, filename="test.mp4",
            file_path="synthetic", duration=20, width=100, height=100, fps=25)
        track = TrackRepository(session).create(video_id=video.id, track_code="T1",
            start_time=0, end_time=20, subject_id=subject)
        category = BehaviourCategoryRepository(session).create(
            project_id=project, code="WALK", name="Walking")
        annotation = AnnotationService(session)
        event = annotation.create_event(video.id, category.id, 1, 2, track_id=track.id)
        annotation.review_event(event.id, decision="approved")
        return video.id, track.id, category.id, event.id


def test_archive_retains_track_and_event_and_prevents_new_annotations(service, projects):
    a = create(service, projects)
    vid, tid, cat, eid = link_research_evidence(a.project_id, a.subject_id)
    b = service.archive(a.project_id, a.subject_id, expected_revision=1, reason="review")
    with SessionLocal.begin() as session:
        assert session.get(Track, tid).subject_id == a.subject_id
        event = session.get(BehaviouralEvent, eid)
        assert event.subject_id == a.subject_id and event.track_id == tid
        assert event.validation_status == "approved"
        annotation = AnnotationService(session)
        for kwargs in (dict(subject_id=a.subject_id), dict(track_id=tid)):
            with pytest.raises(InvalidAnnotationError, match="Archived subjects"):
                annotation.create_event(vid, cat, 3, 4, **kwargs)
        # The historical event can still be read/reviewed, and no-ID
        # video annotations are not blocked by unrelated archived subjects.
        assert annotation.create_event(vid, cat, 3, 4).subject_id is None
        assert session.get(BehaviouralEvent, eid).validation_status == "approved"
    service.restore(b.project_id, b.subject_id, expected_revision=2)
    with SessionLocal.begin() as session:
        event = AnnotationService(session).create_event(vid, cat, 5, 6, track_id=tid)
        assert event.subject_id == a.subject_id


def test_archive_blocks_new_track_links_preserves_existing(service, projects):
    a = create(service, projects)
    vid, tid, _, _ = link_research_evidence(a.project_id, a.subject_id)
    service.archive(a.project_id, a.subject_id, expected_revision=1, reason="inactive")
    with SessionLocal.begin() as session:
        repository = TrackRepository(session)
        unassigned = repository.create(vid, "T2", 0, 10)
        with pytest.raises(ValueError, match="archived subject"):
            repository.assign_subject(unassigned.id, a.subject_id)
        with pytest.raises(ValueError, match="archived subject"):
            repository.create(vid, "T3", 0, 10, subject_id=a.subject_id)
        assert repository.get_by_id(unassigned.id).subject_id is None
        assert repository.assign_subject(tid, a.subject_id).subject_id == a.subject_id


def test_legacy_delete_refuses_referenced_subject(service, projects):
    a = create(service, projects)
    vid, tid, cat, eid = link_research_evidence(a.project_id, a.subject_id)
    with SessionLocal.begin() as session:
        with pytest.raises(ValueError, match="archive"):
            SubjectRepository(session).delete(a.subject_id)
        assert session.get(Track, tid).subject_id == a.subject_id
        assert session.get(BehaviouralEvent, eid).subject_id == a.subject_id
    assert service.get(a.project_id, a.subject_id) == a


def test_legacy_delete_refuses_event_only_reference(service, projects):
    a = create(service, projects)
    vid, tid, cat, eid = link_research_evidence(a.project_id, a.subject_id)
    with SessionLocal.begin() as session:
        TrackRepository(session).assign_subject(tid, None)
        with pytest.raises(ValueError, match="archive"):
            SubjectRepository(session).delete(a.subject_id)
        assert session.get(BehaviouralEvent, eid).subject_id == a.subject_id


def test_unreferenced_legacy_delete_compatibility(service, projects):
    a = create(service, projects)
    with SessionLocal.begin() as session:
        repo = SubjectRepository(session)
        assert repo.delete(a.subject_id)
        assert repo.delete(a.subject_id) is False
    assert service.list_subjects(a.project_id, status="all") == ()


def test_concurrent_duplicate_create(projects):
    barrier = Barrier(2)
    def run(i):
        barrier.wait(timeout=10)
        try:
            return SubjectService(SessionLocal).create(projects[0], "same-code")
        except DuplicateSubjectCodeError:
            return None
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(run, range(2)))
    assert sum(result is not None for result in results) == 1
    assert len(SubjectService(SessionLocal).list_subjects(projects[0])) == 1


def test_concurrent_edits_use_row_lock_and_revision(service, projects):
    a = create(service, projects)
    barrier = Barrier(2)
    def run(i):
        barrier.wait(timeout=10)
        try:
            return SubjectService(SessionLocal).update(
                a.project_id, a.subject_id, expected_revision=1, notes=f"edit-{i}")
        except SubjectRevisionConflict:
            return None
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(run, range(2)))
    winners = [result for result in results if result is not None]
    assert len(winners) == 1 and winners[0].revision == 2
    assert service.get(a.project_id, a.subject_id) == winners[0]
