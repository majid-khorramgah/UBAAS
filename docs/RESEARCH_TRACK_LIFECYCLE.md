# Phase 10.2 — Research Track Lifecycle

## Research Tracks versus algorithm IDs

A research Track is an editable, video-scoped record in `tracks`. It is
separate from a tracker ID in a ByteTrack/BoT-SORT tracking run, the
detector's raw evidence and the project-local research Subject identity.
The new service creates manual, initially unassigned research Tracks.
It does not import algorithm proposals, identify persons, assign subjects,
rewrite raw frame observations or create/edit bounding boxes or trajectories.
Existing Track origin metadata (tracker_name, is_manual) is read-only in
the new service.

```text
Explicit researcher creation -> Active (revision 1)
                               | change code / interval
                               v
                             Active (next revision)
                               | archive with reason
                               v
                             Archived (existing evidence retained)
                               | restore
                               v
                             Active (next revision)
```

## Database upgrade

Revision `1020a1e00001` extends the existing research `tracks` table:

| Field | Purpose |
| --- | --- |
| is_active | Active/archived state (default true) |
| revision | Positive optimistic service revision (default 1) |
| archived_at | Current archive timestamp (null while active) |
| archive_reason | Required nonblank reason up to 500 characters when archived |

Database checks require a positive revision and consistent archive fields.
The migration also adds an index on `behavioural_events.track_id` for the
linked-event containment and deletion guards. Existing records receive active
status and revision 1, without changing IDs, codes, intervals, tracker names,
manual flags, Subject links, event links or raw tracker observations.

New Track codes use trimmed, case-sensitive ASCII identifiers (1–50
characters, letter/digit first, then letters/digits/period/underscore/hyphen).
Uniqueness is per video, including archived records. Renaming frees the old
code; the stable numeric ID is still the canonical reference. Legacy codes
and intervals are preserved by migration, not automatically normalized.

## Python API

```python
from src.database.connection import SessionLocal
from src.services import TrackService

tracks = TrackService(SessionLocal)
# Illustrative IDs: replace with an existing project and its video.
project_id, video_id = 1, 1
track = tracks.create(project_id, video_id, "T0001", 2.0, 10.0)

track = tracks.update(
    project_id, video_id, track.track_id,
    expected_revision=track.revision,
    start_time=1.5, end_time=11.0,
)
track = tracks.archive(
    project_id, video_id, track.track_id,
    expected_revision=track.revision,
    reason="Inactive in current research workflow",
)
track = tracks.restore(project_id, video_id, track.track_id,
                       expected_revision=track.revision)
snapshot = tracks.get(project_id, video_id, track.track_id)
active_page = tracks.list_tracks(project_id, video_id, limit=100)
all_page = tracks.list_tracks(project_id, video_id, status="all")
if len(active_page) == 100:
    next_page = tracks.list_tracks(project_id, video_id,
                                  after_id=active_page[-1].track_id, limit=100)
```

Every operation validates project/video scope and returns immutable detached
`TrackSnapshot` objects. List filters: active (default), archived and all;
ID-ordered keyset pagination with maximum 1000 per page. As with Subject
pagination, changes between separate calls can affect membership.

## Time and linked evidence integrity

- New or explicitly changed intervals require known, finite, nonnegative
  video duration and finite second values satisfying 0 <= start <= end <=
  duration. A single-time Track is allowed (start equals end). No rounding
  or conversion to frame indices is applied. Existing legacy rows are
  preserved; metadata editing/archive/restore do not silently repair them.
- Interval changes must retain **all** linked behavioural events, regardless
  of whether pending, approved or rejected. Expanding or shrinking within
  those boundaries is permitted, including exact event boundaries. A
  conflicting update raises `TrackIntervalConflict` and rolls back the
  entire transaction including any requested code change.
- Archive leaves existing Track ID, Subject link and events untouched. New
  events on archived Tracks and new/changed event-to-Track/time links
  targeting an archived Track are blocked in the relevant existing
  annotation and event repository paths. Historical metadata review still
  works. The event repository uses the Track row lock for track-linked
  event creation and timing/relinking. Explicit low-level detachment of an
  event remains possible for compatibility; archive itself never detaches.
- The existing Track repository's legacy Subject assignment operation now
  locks the Track, rejects changed assignments/detachments on archived Tracks,
  and advances the Track revision on an actual assignment. An existing
  unchanged historical link is a no-op. Full project-safe researcher
  assignment rules and explicit assignment service belong to Phase 10.3.
- Low-level hard deletion now refuses Tracks linked to a Subject or referenced
  by an event, even when archived, rather than silently dropping research
  relationships through FK behavior. It still permits unlinked, unreferenced
  deletion for compatibility. The user-facing TrackService has no hard
  delete. Existing video/project administration/deletion remains unchanged.

## Transactions and scope

The service owns one transaction per call. Row locks and required expected
revisions reject stale concurrent updates. No-op metadata changes keep the
revision and timestamp. Track-related annotation and legacy Subject
assignment acquire the Track lock before Subject locks; linked-event writes
serialize with interval validation via the Track row lock. Concurrent
interval shrink versus annotation creation is exercised on real PostgreSQL.
Database code uniqueness also handles concurrent duplicates.

Exceptions: ValidationError, EntityNotFoundError, DuplicateTrackCodeError,
TrackRevisionConflict, TrackStateError and TrackIntervalConflict.
Legacy repositories raise ValueError for new archived/interval guards.

Project/video scope is not authentication or authorization. Optimistic
revision applies to service and revised supported mutation paths; direct SQL
and unvalidated administrative access can bypass business rules. The
migration deliberately does not add cross-table DB triggers or repair old
source data. Revision is not an audit journal; restore clears the current
archive fields, not a historical record. Full change history/undo is Phase
10.7. Split/merge, manual bounding box editing, occlusion/lost/uncertain
states, assignment/detachment and trajectory management remain later steps.

## Migration and tests

Run on a backed-up research database for schema upgrade and use a dedicated
test database for integration tests:

```powershell
python -m alembic current
python -m alembic upgrade head
python -m alembic check
python -m pytest tests/test_research_track_lifecycle.py -q
```

Do not downgrade a live database just to test; downgrade removes the newly
stored archive metadata and revision counters and the event lookup index.
No dependencies or model weights changed. The existing genuine checkpoint
tests are enabled via the environment variables documented in
[REID_PHASE_ACCEPTANCE.md](REID_PHASE_ACCEPTANCE.md).


## Phase 10.3 extension — explicit assignment

The lifecycle service now also provides researcher-approved assign, reassign,
detach and read-only assignment history. See [Track-to-Subject Assignment
and Detachment](TRACK_SUBJECT_ASSIGNMENT.md) for confirmation, event
conflict rules, journal persistence and limitations. Earlier creation of
unassigned Tracks, interval editing, archive/restore and revision semantics
remain unchanged.


## Phase 10.4 extension — consumed Tracks

TrackEditService implements explicit split/merge with new manual Tracks and
the previous Tracks archived as consumed. Linked events move with a recorded
original/new Track relationship when compatible; incompatible events block
the entire edit. Ordinary restoration of a consumed source and legacy
hard deletion of topology participants are blocked, while ordinary
archive/restore remains available for non-consumed results.
See [Track Split and Approved Merge](TRACK_SPLIT_MERGE.md).


## Phase 10.7 Part 4

See [Lifecycle and topology undo/redo](TRACK_LIFECYCLE_TOPOLOGY_UNDO_REDO.md) for the new compensation service, constraints, and migration.
