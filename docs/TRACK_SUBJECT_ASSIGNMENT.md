# Phase 10.3 — Track-to-Subject Assignment and Detachment

## Purpose and identity semantics

A research Track describes an observed track over a video interval; a research
Subject is a pseudonymous identity within a project. Neither is an algorithm
tracking proposal or a real-world personal identity. Re-ID and continuity
candidates **propose only**. This phase introduces explicit researcher approvals,
not automatic identity association, face recognition, cross-project matching,
or automatic rewriting of annotations. A Subject may have multiple Tracks
within its project (including different videos or overlapping ranges).
Deduplication, split/merge and broader integrity checks remain later phases.

## Public API

Use the existing `TrackService` with a factory that creates fresh Sessions
(e.g. `SessionLocal`). Each operation has its own transaction. Use positive
integer IDs from the current research project/video and the current Track
revision. These examples use hypothetical IDs; use actual researcher-selected
records when calling the API in an application.

```python
from src.database.connection import SessionLocal
from src.services import TrackService

service = TrackService(SessionLocal)
track = service.get(project_id=1, video_id=2, track_id=3)

# Only an unassigned active Track can be assigned.
track = service.assign_subject(
    track.project_id, track.video_id, track.track_id,
    subject_id=10, expected_revision=track.revision,
    confirmed=True, reviewer_id="R-001", reason="Manually checked continuity",
)

# An explicit different target and the existing link are required.
track = service.reassign_subject(
    track.project_id, track.video_id, track.track_id,
    expected_subject_id=10, subject_id=11,
    expected_revision=track.revision, confirmed=True,
    reviewer_id="R-001", reason="Corrected incorrect association",
)

# Detachment leaves the Track itself and all existing events intact.
track = service.detach_subject(
    track.project_id, track.video_id, track.track_id,
    expected_subject_id=11, expected_revision=track.revision,
    confirmed=True, reviewer_id="R-001", reason="Insufficient identity evidence",
)

decisions = service.list_assignment_history(
    track.project_id, track.video_id, track.track_id, after_revision=0, limit=100,
)
```

The example reassignment is valid only if existing linked events do not
conflict with Subject 11. Do not set confirmation automatically on a model
proposal. The future GUI must collect a real affirmative researcher action,
a pseudonymous reviewer identifier and a reason. The caller supplies the
reviewer identifier; this is not an authenticated account or authorization
mechanism. Reviewer IDs are trimmed 1–80 character ASCII codes (first letter
or digit, then letters, digits, dot, underscore or hyphen). Reasons are
trimmed Unicode text of 1–500 characters without NUL or surrogate code points;
avoid personal identifiers in the reason.

| Operation | Previous link | New link |
| --- | --- | --- |
| assign | null | selected active Subject |
| reassign | explicitly expected Subject | different active Subject |
| detach | explicitly expected Subject | null |

The Track must be active for each operation. The new Subject must be active
and in the same project. An archived previous Subject can be detached or
replaced on an active Track; historical links remain readable. Assigning an
already assigned Track, detaching an unassigned Track and replacing a Subject
with itself are invalid transitions, not silent no-ops. Stale Track revisions
raise `TrackRevisionConflict`; mismatched current link, inactive target or
conflicting events raise `TrackAssignmentConflict` (a `ValidationError`);
archived Tracks raise `TrackStateError`; invalid input raises
`ValidationError`; missing or out-of-scope records raise
`EntityNotFoundError`. A failed transaction leaves the link, revision, and
approval history unchanged. On stale/conflicting edits, reload and review.

## Annotation preservation

Before assign/reassign, check every linked event (approved, rejected, pending,
or other stored status). A historical non-null subject different from the
requested target, or an out-of-scope linked event, blocks the assignment.
A null event Subject is not inferred retroactively. Detachment never changes
an event's Subject, Track, status, time or last-modified metadata. Thus a
detached Track can still have historically subject-labelled events, and a
different assignment can remain blocked after detachment. Resolving those
events requires a separate, explicit annotation correction workflow; Phase
10.3 neither auto-corrects nor deletes them. New annotations through
`AnnotationService` continue to infer the assigned Subject or respect an
explicit matching Subject. The direct behavioural-event repository also
validates Track-linked identity/project consistency on creation and when
Track, Subject or time fields change. Metadata-only historical reviews remain
possible, including on archived Tracks. The direct repository does not
retroactively infer a missing event Subject.

## Stored approval provenance

Migration `1030a1e00001` (after `1020a1e00001`) adds
`track_assignment_decisions` without altering historic Track or Subject
rows. There is no fictional backfill of decisions for existing links.

Each explicit successful operation increments the Track revision once and
records a decision in the same transaction:

- decision ID and Track ID;
- resulting Track revision (unique per Track);
- previous/new numeric Subject IDs, nullable to represent unassigned state;
- operation, reviewer pseudonym, explanation and timezone-aware creation time.

History is read-only through the service, scoped to the project/video/Track,
ordered by revision, and returned as frozen `TrackAssignmentSnapshot` objects.
It supports keyset pagination (`after_revision`, exclusive) with a 1–1000
record page limit. Gaps can occur due to ordinary Track lifecycle/metadata
edits or earlier legacy changes; it is not a complete Track revision log.

The previous/new Subject IDs are historical scalar values rather than
SET NULL foreign keys. The service verifies the new subject and repository
hard-deletion of a Subject referenced by a decision is blocked. The legacy
Track hard-delete path also blocks any Track with decision history. Normal
archive/restore preserves decisions. Project/video administrative deletion
cascades through Track to the journal; raw SQL, database owners and direct ORM
mutations are not prevented from editing/deleting it. This is an append-only
**service contract**, not an authenticated, tamper-evident audit ledger.
A full revision history/undo/redo design remains Phase 10.7.

The prior `TrackRepository.create(..., subject_id=...)` and
`assign_subject(...)` remain for compatibility with legacy callers before
an explicit decision is recorded; changed links check project scope,
archived state and linked-event conflicts. Unchanged legacy calls remain
no-ops, and legacy operations do not create a fictional approval.
Once a decision exists, further actual changes via legacy assignment are
blocked: use the public `TrackService` methods instead.

## Concurrency and integrity

All supported Track identity changes lock the Track before locking the
new Subject. Track revision and expected prior identity are checked while
locked. Subject lifecycle/archive writes serialize on the target Subject row.
Event creation and identity/time edits lock the target Track before checking
compatibility; no simultaneous inconsistent assignment can succeed through
these paths. Event updates lock the event first, but the assignment service
does not lock individual event rows: it tests their committed values while
holding the Track lock. Existing direct SQL/admin paths can bypass these
rules; no cross-table DB trigger is introduced.

The journal has a foreign key to Track, constraints requiring legal
assign/reassign/detach shapes, positive historical IDs and revisions, and
nonblank approval text. Unique (Track, resulting revision) also supports
ordered history reads. Subject-history indexes support legacy deletion
guards. The journal insert and Track update are atomic.

## Upgrade and verification

Back up important databases before applying migrations. Use a dedicated test
database and keep the previous genuine checkpoint environment variables set
when testing all optional checkpoint integrations.

```powershell
python -m alembic current
python -m alembic upgrade head
python -m alembic check
python -m pytest tests/test_track_subject_assignment.py -q
python -m pytest tests/test_track_subject_assignment.py tests/test_research_track_lifecycle.py tests/test_subject_lifecycle.py tests/test_media_repositories.py tests/test_annotation_repositories.py tests/test_annotation_service.py tests/test_database_integrity.py tests/test_database_schema.py tests/test_reid_phase_acceptance.py -q
python -m pytest tests/ -q -rs
```

Downgrade removes the decision journal and its history but retains current
Track links/revisions. Do not downgrade a live research database to test
this behavior. No dependency, checkpoint or model changes are required.
See `docs/verification/PHASE_10_3.md` for actual local test results and
researcher-confirmed baseline.

Next: Phase 10.4 — Track Split and Approved Merge.


## Phase 10.4 extension — topology edits

TrackEditService now supports explicit split/merge, preserving the source
Subject IDs and prior approval history. Outputs inherit the source's current
Subject only when active and same-project (or null), and merge requires equal
current assignments. Inheritance is recorded in the topology journal rather
than fake assignment decisions; subsequent changes use TrackService.
Before moving compatible events, Phase 10.4 acquires row locks on the
source Tracks in ascending ID order, then the inherited Subject and events.
EventRepository update/delete now locks old/proposed Track IDs first,
then the event, replacing the event-first lock order described for Phase 10.3.
This serializes event movement and ordinary event edits. For full rules,
see [Track Split and Approved Merge](TRACK_SPLIT_MERGE.md).


## Phase 10.7 Part 3 — assignment undo/redo

Original decisions remain available via list_assignment_history. Researcher-approved compensations now use TrackAssignmentRevisionService and a separate journal. See [Track assignment undo/redo](TRACK_ASSIGNMENT_UNDO_REDO.md) for stack semantics, evidence constraints and migration.
