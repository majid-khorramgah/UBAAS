"""Project-scoped, pseudonymous research subject lifecycle (Phase 10.1)."""
from dataclasses import dataclass
from datetime import datetime, timezone
import re
from typing import Callable

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.database.models import Project, Subject
from src.database.repositories.subject_repository import SubjectRepository
from src.services.exceptions import EntityNotFoundError, ValidationError


class DuplicateSubjectCodeError(ValidationError):
    """A project already reserves this code (active or archived)."""


class SubjectRevisionConflict(ValidationError):
    """A researcher is editing a stale subject snapshot."""


class SubjectStateError(ValidationError):
    """The requested transition is not permitted in the current state."""


@dataclass(frozen=True)
class SubjectSnapshot:
    subject_id: int
    project_id: int
    subject_code: str
    notes: str | None
    is_active: bool
    revision: int
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None
    archive_reason: str | None


_UNSET = object()
_CODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,49}")
_ID_MAX = 2**31 - 1
_REVISION_MAX = 2**63 - 1
MAX_NOTES = 10_000
MAX_ARCHIVE_REASON = 500
MAX_PAGE = 1000


def _integer(value, name, *, minimum=1, maximum=_ID_MAX):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValidationError(f"Invalid {name}.")
    return value


def _code(value):
    if not isinstance(value, str) or not _CODE.fullmatch(value.strip()):
        raise ValidationError("Subject code must be 1–50 ASCII letters/digits with optional . _ -.")
    return value.strip()


def _notes(value):
    if value is not None and (
        not isinstance(value, str) or len(value) > MAX_NOTES or "\x00" in value
        or any(0xD800 <= ord(c) <= 0xDFFF for c in value)
    ):
        raise ValidationError("Invalid subject notes.")
    return value


def _reason(value):
    if not isinstance(value, str):
        raise ValidationError("Archive reason required.")
    value = value.strip()
    if (not value or len(value) > MAX_ARCHIVE_REASON or "\x00" in value
            or any(0xD800 <= ord(c) <= 0xDFFF for c in value)):
        raise ValidationError("Archive reason must be 1–500 characters.")
    return value


def _snapshot(subject: Subject) -> SubjectSnapshot:
    return SubjectSnapshot(
        subject.id, subject.project_id, subject.subject_code, subject.notes,
        subject.is_active, subject.revision, subject.created_at, subject.updated_at,
        subject.archived_at, subject.archive_reason,
    )


def _check_project(session, project_id):
    if session.scalar(select(Project.id).where(Project.id == project_id)) is None:
        raise EntityNotFoundError("Project not found.")


def _translate_integrity(exc):
    constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
    if constraint == "uq_subject_project_code":
        raise DuplicateSubjectCodeError("Subject code already reserved in this project.") from exc
    if constraint == "subjects_project_id_fkey":
        raise EntityNotFoundError("Project not found.") from exc
    raise exc


class SubjectService:
    """Each operation owns a fresh transaction and returns detached snapshots.

    User-facing writes are project-scoped; archiving is never a hard delete.
    Existing research Track/Subject relationships and historical events remain
    unchanged. Code uniqueness includes archived subjects. No actual identity
    resolution, track assignment, or history/undo operation is performed.
    """
    def __init__(self, session_factory: Callable[[], Session]):
        if not callable(session_factory):
            raise TypeError("session_factory must create a fresh Session")
        self._session_factory = session_factory

    def create(self, project_id: int, subject_code: str, *,
               notes: str | None = None) -> SubjectSnapshot:
        project_id = _integer(project_id, "project ID")
        subject_code = _code(subject_code)
        notes = _notes(notes)
        try:
            with self._session_factory() as session, session.begin():
                _check_project(session, project_id)
                return _snapshot(SubjectRepository(session).create(
                    project_id, subject_code, notes,
                ))
        except IntegrityError as exc:
            _translate_integrity(exc)

    def get(self, project_id: int, subject_id: int) -> SubjectSnapshot:
        project_id = _integer(project_id, "project ID")
        subject_id = _integer(subject_id, "subject ID")
        with self._session_factory() as session, session.begin():
            subject = SubjectRepository(session).get_scoped(project_id, subject_id)
            if subject is None:
                raise EntityNotFoundError("Subject not found in this project.")
            return _snapshot(subject)

    def list_subjects(
        self, project_id: int, *, status: str = "active",
        after_id: int = 0, limit: int = 100,
    ) -> tuple[SubjectSnapshot, ...]:
        """Stable ID-keyset pagination; pass last subject_id as next after_id."""
        project_id = _integer(project_id, "project ID")
        after_id = _integer(after_id, "after ID", minimum=0)
        limit = _integer(limit, "page limit", maximum=MAX_PAGE)
        if not isinstance(status, str) or status not in ("active", "archived", "all"):
            raise ValidationError("Invalid subject status filter.")
        active = {"active": True, "archived": False, "all": None}[status]
        with self._session_factory() as session, session.begin():
            _check_project(session, project_id)
            rows = SubjectRepository(session).list_page(
                project_id, is_active=active, after_id=after_id, limit=limit)
            return tuple(_snapshot(subject) for subject in rows)

    def _locked(self, session, project_id, subject_id, expected_revision):
        project_id = _integer(project_id, "project ID")
        subject_id = _integer(subject_id, "subject ID")
        expected_revision = _integer(expected_revision, "expected revision", maximum=_REVISION_MAX)
        subject = SubjectRepository(session).lock_subject(subject_id, project_id=project_id)
        if subject is None:
            raise EntityNotFoundError("Subject not found in this project.")
        if subject.revision != expected_revision:
            raise SubjectRevisionConflict("Subject revision changed; reload before editing.")
        return subject

    @staticmethod
    def _advance(subject):
        if subject.revision == _REVISION_MAX:
            raise SubjectStateError("Subject revision limit reached.")
        subject.revision += 1

    def update(
        self, project_id: int, subject_id: int, *, expected_revision: int,
        subject_code: str | None = None, notes=_UNSET,
    ) -> SubjectSnapshot:
        """Update active subject; omitted notes unchanged, None explicitly clears."""
        if subject_code is not None:
            subject_code = _code(subject_code)
        if notes is not _UNSET:
            notes = _notes(notes)
        try:
            with self._session_factory() as session, session.begin():
                subject = self._locked(session, project_id, subject_id, expected_revision)
                if not subject.is_active:
                    raise SubjectStateError("Restore archived subject before editing.")
                changed = False
                if subject_code is not None and subject.subject_code != subject_code:
                    subject.subject_code = subject_code
                    changed = True
                if notes is not _UNSET and subject.notes != notes:
                    subject.notes = notes
                    changed = True
                if changed:
                    self._advance(subject)
                    session.flush()
                return _snapshot(subject)
        except IntegrityError as exc:
            _translate_integrity(exc)

    def archive(self, project_id: int, subject_id: int, *, expected_revision: int,
                reason: str) -> SubjectSnapshot:
        """Retain the ID, reserved code and all existing linked evidence."""
        reason = _reason(reason)
        with self._session_factory() as session, session.begin():
            subject = self._locked(session, project_id, subject_id, expected_revision)
            if not subject.is_active:
                raise SubjectStateError("Subject is already archived.")
            self._advance(subject)
            subject.is_active = False
            subject.archived_at = datetime.now(timezone.utc)
            subject.archive_reason = reason
            session.flush()
            return _snapshot(subject)

    def restore(self, project_id: int, subject_id: int, *,
                expected_revision: int) -> SubjectSnapshot:
        """Reactivate an archived subject without assigning or moving tracks."""
        with self._session_factory() as session, session.begin():
            subject = self._locked(session, project_id, subject_id, expected_revision)
            if subject.is_active:
                raise SubjectStateError("Subject is already active.")
            self._advance(subject)
            subject.is_active = True
            subject.archived_at = None
            subject.archive_reason = None
            session.flush()
            return _snapshot(subject)
