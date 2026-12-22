# Phase 10.7 Part 4 — Track lifecycle and split/merge undo/redo

The researcher can compensate Track creation, metadata edits (code and interval),
archive/restore and approved split/merge. Compensation is append-only. It never
hard-deletes a Track, or changes raw detection/tracking observations, Subject
assignments or annotation labels. Reviewer confirmation is mandatory for each
compensation.

## Lifecycle

Existing TrackService.create/update/archive/restore calls now journal actual
before/after states with the resulting revision (no-op updates do not journal).
Original calls retain their existing signatures; the original lifecycle entries
have no authenticated reviewer identity, while compensations require a reviewer
pseudonym and reason. Existing database records are not backfilled.

A TrackLifecycleRevisionService uses the same session factory and project/video
scope. Call history() to inspect original and compensation records, then use
the current Track revision after researcher confirmation:

```python
from src.database.connection import SessionLocal
from src.services import TrackLifecycleRevisionService
service = TrackLifecycleRevisionService(SessionLocal)
scope = (project_id, video_id, track_id)
track = service.get(*scope)
change = service.apply(*scope, operation="undo",
    expected_revision=track.revision, confirmed=True,
    reviewer_id="R-01", reason="Reviewed previous lifecycle edit")
```

Redo is a fresh confirmation with a fresh revision. LIFO replay is limited to the
current consecutive lifecycle revision segment. A later normal lifecycle edit
invalidates redo. A gap (e.g. assignment, state, topology) prevents undo across
that gap; new lifecycle edits can start a new segment. Creation undo archives
an otherwise unreferenced Track; it retains the ID and reserves the code.
Tracks with assignments, events, geometry, state or topology lineage cannot
undo creation. Metadata compensation cannot exclude any historical event,
box or state interval, and code uniqueness is enforced by PostgreSQL.

Legacy repository hard deletion now blocks any Track that has service lifecycle
history, research geometry or state history; genuinely unreviewed and
unreferenced repository-created legacy Tracks remain deletable. Original
TrackService calls still provide their existing lifecycle functionality.

## Split and merge

TrackTopologyRevisionService.apply() takes an original operation ID, scope,
operation (undo/redo), and a mapping of every participant Track ID to its
current revision. The original source/result IDs never change. With the original
split applied, sources are archived and outputs active. After undo they are
reversed. Redo uses the same outputs rather than creating duplicate Tracks.
The original event move journal supplies the exact old and new Track IDs;
only the Track link of each still-present event is moved. Its identity,
time interval, approval and content are preserved (normal update timestamp
can change). All rows are locked in deterministic Track-ID then event-ID order.

```python
from src.services import TrackService, TrackTopologyRevisionService
from src.database.connection import SessionLocal
topology = TrackTopologyRevisionService(SessionLocal)
tracks = TrackService(SessionLocal)
decision = topology.get_operation(project_id, video_id, operation_id)
participants = decision.source_track_ids + decision.result_track_ids
revisions = {tid: tracks.get(project_id, video_id, tid).revision for tid in participants}
compensation = topology.apply(project_id, video_id, operation_id,
    operation="undo", expected_revisions=revisions, confirmed=True,
    reviewer_id="R-01", reason="Reviewed original split or merge")
```

A stale token, wrong direction, missing/extra event, changed link, inconsistent
interval, inactive inherited Subject, conflicting Subject labels, or subsequent
Track revision blocks the entire transaction. Any geometry/state history on a
participant also blocks topology compensation: geometry/state transfer is not
implemented. Existing events may have updated notes/status or times if the
current links and destination intervals remain compatible. The split boundary
rule is rechecked on redo. This conservative policy deliberately does not
automatically rebase topology over later operations, even when those operations
were independently undone. An undone source may be edited or split again;
its earlier redo then becomes unavailable. Ordinary restore cannot activate an
applied source or undone output. No automatic deletion or relabelling occurs.
Inherited assignments on newly created results are still not original assignment
decisions. Arbitrary event reassignment outside a split/merge is not provided.

Both history methods are keyset-paginated. The journals are service-level
provenance, not an authenticated or tamper-proof ledger. Administrative SQL and
project/video cascade deletion remain outside the protection model.

## Database

Migration 1073a1e00001 follows 1072a1e00001 and adds
track_lifecycle_revisions and track_topology_revisions. Upgrade preserves
existing rows and operations. Empty journals can be downgraded; populated
journals block downgrade to preserve provenance. No additional dependencies.
Unified cross-domain revision history, global undo and GUI controls are not
included in this phase.


## Phase 10.7 Part 5 integration

See [Unified revision history](UNIFIED_REVISION_HISTORY.md) for the common read API and explicit domain-selected compensation gateway. Existing domain rules remain unchanged.
