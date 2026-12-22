# Phase 10.1 — Subject Lifecycle

## Purpose and boundary

A UBAAS Subject is a pseudonymous, project-local research identity. It is
not the algorithm's temporary tracker ID, a detection, a raw tracker
proposal or an inferred real-world identity. Subject creation is an explicit
researcher/application action. Nothing in detection, tracking, Re-ID review
or evaluation creates or assigns subjects automatically.

The service creates, reads, lists, edits, archives and restores Subjects.
Full Track lifecycle, assignment/detachment, split/merge and revision
history are scheduled for later Phase 10 stages.

## Lifecycle and database

```text
Create -> Active (revision 1)
          | edit metadata -> Active (next revision)
          | archive with reason
          v
        Archived (next revision; existing research evidence retained)
          | restore
          v
        Active (next revision)
```

Existing table `subjects` retains its primary key, project foreign key,
project-scoped unique subject code, notes and timestamps. Migration
`1010a1e00001` adds four fields without deleting rows or changing foreign keys:

| Field | Meaning |
| --- | --- |
| is_active | True for active; false for archived. Default true. |
| revision | Positive monotonic service version, starting at 1 |
| archived_at | UTC timestamp of current archive, null while active |
| archive_reason | Required nonblank reason when archived, max 500 chars; null while active |

The database constrains revision to be positive and enforces consistency
of active/archive metadata. Existing subjects acquire active status and
revision 1, with null archive fields. Existing codes, notes, timestamps,
IDs, tracks and annotations are not changed.

The database-level uniqueness constraint covers all current codes within
a project, including archived rows. New codes use 1–50 ASCII characters
starting with a letter/digit, then letters, digits, dots, underscores or
hyphens; outer whitespace is trimmed. Codes remain case-sensitive (matching
the existing database constraint). Existing legacy codes are not
rewritten. Notes allow Unicode, null or up to 10,000 characters. Avoid
using actual names or sensitive identifying information as codes/notes.

## Python API

```python
from src.database.connection import SessionLocal
from src.services import SubjectService

subjects = SubjectService(SessionLocal)
# Replace this illustrative value with an existing project ID.
project_id = 1
subject = subjects.create(project_id, "S0001", notes="Research pseudonym")

subject = subjects.update(
    project_id, subject.subject_id,
    expected_revision=subject.revision,
    notes="Updated research note",
)
# Current code can be explicitly changed with subject_code=...
# Omit notes to leave unchanged; notes=None explicitly clears them.

archived = subjects.archive(
    project_id, subject.subject_id,
    expected_revision=subject.revision,
    reason="No longer needed in the active research workflow",
)
restored = subjects.restore(
    project_id, archived.subject_id, expected_revision=archived.revision
)
current = subjects.get(project_id, restored.subject_id)
active_page = subjects.list_subjects(project_id, limit=100)
all_page = subjects.list_subjects(project_id, status="all")
if len(active_page) == 100:
    next_page = subjects.list_subjects(
        project_id, after_id=active_page[-1].subject_id, limit=100
    )
```

The service takes a fresh SQLAlchemy session factory and owns one transaction
per operation. It returns immutable detached `SubjectSnapshot` values.
Every read/mutation is scoped to a supplied project ID; a subject ID from
another project is reported as not found. Creating or listing a missing
project is rejected. This is a data-scope check, not user authentication or
authorization.

List filters: `active` (the default), `archived` and `all`. Pagination is
ordered by immutable subject ID, with default page size 100 and maximum
1000. Use the last ID as the exclusive cursor. The list is not a persistent
cross-call snapshot if status or data changes between requests.

## Integrity and archive semantics

- A unique project/code constraint handles concurrent duplicates. A failed
  rename rolls back all fields. New service codes are exact/case-sensitive
  after normalization; renaming frees the old code (code history is not
  reserved forever). The numeric subject ID remains stable.
- Update, archive and restore require the expected current revision. A
  database row lock and revision comparison prevent lost updates between
  cooperating service writers. No-op metadata updates keep the same
  revision/timestamp. Stale edits raise `SubjectRevisionConflict`.
- Invalid states raise `SubjectStateError`: restore an archived subject
  before modifying its metadata; archive an active subject only.
- Archiving keeps the subject record, its current code, notes, existing
  Track links and historical behavioural events, including approved data.
  Restore clears current archive fields and preserves the ID.
- Existing low-level TrackRepository create/assign calls reject a new
  archived target under the subject lock. Existing unchanged links remain
  valid; no new assignment service is introduced. The existing annotation
  service rejects new events on archived subjects, including an implied
  subject via a Track. Historical events remain available for review.
- The legacy low-level SubjectRepository.delete operation now refuses
  subjects referenced by Tracks or behavioural events, preventing its
  previous FK SET NULL behavior from silently removing relationships.
  It still permits unreferenced deletion for compatibility. User-facing
  workflows must use the archive/restore service, which has no hard-delete
  method. Project deletion and direct database administration keep the
  existing database behavior.
- Revision is an optimistic concurrency token, not an audit journal.
  Restoring clears the *current* archive reason/time. No actor history,
  old-code reservation, undo/redo, authorization, or data-retention policy
  is added at this stage. Direct SQL/legacy mutations outside supported
  service rules can bypass business validation and revision handling.

Exceptions: `ValidationError` (invalid parameters), `EntityNotFoundError`
(missing/out-of-scope entity), `DuplicateSubjectCodeError`,
`SubjectRevisionConflict`, and `SubjectStateError`.
Legacy repository archive/deletion guards raise ValueError.

## Migration and testing

Use a dedicated test PostgreSQL database. Back up any important research
database before upgrading. The migration is additive and initializes all
existing records without deleting them.

```powershell
python -m alembic current
python -m alembic upgrade head
python -m alembic check
python -m pytest tests/test_subject_lifecycle.py -q
```

The downgrade removes lifecycle fields and thus loses recorded archive
state, reason, timestamp and revision information even though original
subjects and foreign keys remain. Do not downgrade a research database
merely to test this feature.

No new packages or model artifacts required.


## Phase 10.3 extension — research Track relationships

New researcher approvals are made using the scoped TrackService assignment
API. New targets must be active Subjects within the same project. Subject
archive preserves historical Track connections; active Tracks may detach
or replace an archived prior Subject with an explicit decision. Subjects
referenced by assignment history are also protected from legacy hard
deletion. See [Track-to-Subject Assignment and
Detachment](TRACK_SUBJECT_ASSIGNMENT.md).
