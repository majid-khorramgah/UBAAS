# Phase 10.4 — Track Split and Approved Merge

## Scope and research semantics

This phase edits researcher-owned Track records, not tracker proposals,
detections, raw frames, embeddings, source video or observation records.
Split/merge is **explicitly approved by a researcher**, never automatically
executed from a Re-ID or tracking score. Source Tracks retain their existing
IDs, metadata, original interval, Subject and earlier assignment history;
they become archived (consumed). Replacement Tracks have new research IDs,
new unique codes, revision 1, manual provenance (`is_manual=True`) and no
attributed tracker name. The edit journal links them to their actual source
Tracks. No event, media or detection data is copied or fabricated.

## Public API

`TrackEditService` takes a factory that produces fresh SQLAlchemy Sessions.
Every edit is a single transaction. Obtain current immutable Track snapshots
with `TrackService.get/list_tracks`; provide actual project/video/Track
IDs and current revisions. Example IDs and codes below are hypothetical.

```python
from src.database.connection import SessionLocal
from src.services import TrackService, TrackEditService

tracks = TrackService(SessionLocal)
edits = TrackEditService(SessionLocal)
source = tracks.get(project_id=1, video_id=2, track_id=3)

split = edits.split_track(
    source.project_id, source.video_id, source.track_id,
    expected_revision=source.revision, split_time=12.5,
    left_code="T003-L", right_code="T003-R",
    confirmed=True, reviewer_id="R-001", reason="Reviewed identity discontinuity",
)
left, right = split.results

# Only when these two current fragments truly should be joined again.
merged = edits.merge_tracks(
    left.project_id, left.video_id, left.track_id, right.track_id,
    first_expected_revision=left.revision,
    second_expected_revision=right.revision,
    merged_code="T003-M", max_gap_seconds=0.0,
    confirmed=True, reviewer_id="R-001", reason="Confirmed the same subject",
)
decision = merged.decision
history = edits.list_operations(left.project_id, left.video_id)
moves = edits.list_event_moves(
    left.project_id, left.video_id, decision.operation_id,
    after_event_id=0, limit=100,
)
```

Both APIs require `confirmed=True` (literal boolean), a reviewer pseudonym
matching the existing 1–80 character ASCII rule and a nonblank 1–500 character
Unicode reason. These are caller-supplied approval fields, not authenticated
identity or authorization. The future GUI must collect explicit human
approval. Do not call these operations automatically from a model result.

### Split

- One active, unconsumed, positive-duration source with a valid finite interval
  in the known video duration, and a split time strictly inside the source.
  Zero-length sources cannot be split.
- Two distinct unused codes (reserved even by archived Tracks). Both new
  Tracks inherit the source's current Subject, including null. A non-null
  inherited Subject must be active and in the project. Explicit later
  reassignment/detachment remains a separate Phase 10.3 operation.
- The first interval is `[source_start, split_time]` and the second is
  `[split_time, source_end]`; they share only the boundary as continuous-time
  metadata. Exact frame-boundary geometry handling belongs to later phases.
- A fully contained existing event moves to the corresponding result.
  Events ending at the cut go left unless their start is also the cut.
  A point event exactly at the cut goes right. Events starting at the cut
  go right. An event straddling the cut blocks the entire operation; never
  silently truncate, duplicate, delete, split or relabel a research event.

### Merge

- Exactly two distinct active unconsumed positive-duration source Tracks
  scoped to the same project and video. IDs may be supplied in either order;
  audit/source order is chronological, while locking order is ascending ID.
- The current Subject IDs must be exactly equal (both null or the same
  non-null active project Subject). A mixture of null and assigned or
  different Subjects is not implicitly resolved. Resolve explicitly first.
- Intervals must be disjoint or touch. Overlapping Tracks are refused until
  there is a dedicated overlap-resolution and geometry policy.
- The observed metadata gap (second start minus first end) must be no larger
  than the finite nonnegative caller-specified `max_gap_seconds` (default 0).
  There is no hidden threshold, interpolation or synthetic observation.
  The resulting range is the envelope from first start to second end; a
  nonzero gap does **not** establish continuous visibility, movement or
  behaviour in that gap. It is recorded separately in the approval journal.
- All existing events from the two sources move to the result, retaining
  their original IDs, timestamps and labels.

Both edit types reject an invalid legacy source interval, archived source
or inherited Subject, missing/out-of-scope entity, stale revision, reserved
result code, or contradictory evidence. All linked events, not just approved
ones, are checked for their original video/project, finite ordered interval
contained in their source and project-scoped explicit Subject. A non-null
event Subject must not conflict with a non-null source Subject. Each output
group may contain at most one distinct non-null event Subject, even on an
unassigned source; different groups of a split may carry different explicit
labels. No event Subject is automatically set or erased. This conservative
policy includes rejected events pending explicit correction. The maximum
number of moved events per single operation is 10,000; an over-budget
operation fails without partial changes.

Errors: `TrackEditConflict` (validation subtype) for topology/evidence
conflicts; existing `TrackRevisionConflict`, `TrackStateError`,
`DuplicateTrackCodeError`, `EntityNotFoundError` and `ValidationError`
for revision, state, code, scope and input errors. Reload following conflicts
or stale input. Any failure rolls back the new Tracks, source archive states,
event transfers and all provenance.

## History and evidence

Migration `1040a1e00001` follows `1030a1e00001`. It creates:

- `track_edit_operations`: operation ID and video scope; one or two source
  IDs and their resulting archived revisions; one or two replacement IDs and
  original replacement codes; inherited Subject ID; interval envelope; cut
  or actual/allowed gap; event count, reviewer, reason and creation time.
- `track_edit_event_moves`: per-operation original event ID, old Track ID,
  and new Track ID. Event IDs are historical scalars so a later independent
  legacy event deletion does not erase the move history.

Existing Track and assignment journals are not rewritten or backfilled. The
original Track ID/range/Subject/tracker provenance are preserved; every
consumed source revision increases once and is archived with the supplied
reason/time. Existing event **Track links** change to new IDs and normal
ORM last-modified time is updated. Event ID, project/video, Subject, category,
segment, interval, confidence, notes, validation status and creation time
are not modified. No event is duplicated. Event links are journaled before
the transaction commits. Assignment history is not copied to children or
fabricated as new assignment approvals: inherited identity is documented in
the topology decision itself.

`TrackEditResult` contains an immutable `decision` plus archived source and
active replacement Track snapshots. `get_operation` and
`list_operations` provide immutable historical decision snapshots even
after later result edits. History is project/video-scoped; optional
`track_id` filters operations where it is a source or result.
`list_event_moves` returns immutable per-event move snapshots. Both lists
are keyset-paginated (exclusive operation ID or event ID), max 1,000 per
page. Retained source/result IDs support chained edits and lineage tracing.

A consumed Track cannot be restored via ordinary TrackService.restore; doing
so would produce duplicate active research paths. An active replacement can
be edited and archived/restored normally until it is itself consumed.
A future explicit undo/redo (Phase 10.7) must handle lineage, revision and
event links together. The legacy Track repository blocks hard deletion
and actual implicit assignments for any topology participant. Use explicit
TrackService assignment operations on active results.

The provenance tables include row-shape checks, distinct source/output ID
checks, positive revisions/IDs, finite range and gap checks, event-move
uniqueness and indexed lineage reads. Service-level validation enforces
cross-row scope, current topology, source consumption, the exact event
grouping and journal counts; these are not fully enforced by DB triggers.
Ordinary archive and service edits preserve history, but raw SQL/admin
mutations and project/video/Track database deletion can affect or cascade
provenance. The journal is read-only through the public service, not a
tamper-proof audit system.

## Concurrency and transaction ordering

All source row locks are acquired in ascending Track ID order, before the
inherited Subject and then affected event rows. Existing assignment,
annotation and lifecycle paths continue to lock Track first. Phase 10.4
changes the event repository update/delete lock protocol from event-first
to old/proposed Track locks in ascending order followed by the event row.
The observed current link is rechecked under lock; a link that changed
during lock acquisition fails rather than silently retargeting the edit.
Track-scoped metadata-only reviews can still operate on archived historical
events (when they still exist). Annotation creation validates the current
active Track once locked. All operations and event moves commit atomically.
This is a service/repository contract, not a guarantee for arbitrary direct
SQL, ORM mutations or client-authentication behavior.

## Migration and testing

Back up valuable databases. Apply new migration on the usual dedicated test
database, then run:

```powershell
python -m alembic current
python -m alembic upgrade head
python -m alembic check
python -m pytest tests/test_track_split_merge.py -q
python -m pytest tests/test_track_split_merge.py tests/test_track_subject_assignment.py tests/test_research_track_lifecycle.py tests/test_subject_lifecycle.py tests/test_media_repositories.py tests/test_annotation_repositories.py tests/test_annotation_service.py tests/test_database_integrity.py tests/test_database_schema.py tests/test_reid_phase_acceptance.py -q
python -m pytest tests/ -q -rs
```

**Downgrade is not undo:** removes lineage tables, does not reverse any
Track archive, child creation or event move, and removes the provenance
used to guard ordinary restores. Do not downgrade a live research database
to test this. No new dependencies or weights are required. Real footage
accuracy/identity decisions remain scientific and researcher validation
tasks. See docs/verification/PHASE_10_4.md for measured results.

Next: Phase 10.5 — Manual Bounding Box Creation and Correction.


## Phase 10.7 Part 4

See [Lifecycle and topology undo/redo](TRACK_LIFECYCLE_TOPOLOGY_UNDO_REDO.md) for the new compensation service, constraints, and migration.
