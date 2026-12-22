# Phase 10.7 Part 3 — Track/Subject assignment undo and redo

## Scope and invariants

A Track is a research trajectory instance; a Subject is a researcher-approved,
project-local pseudonymous research identity. This phase only reverses or repeats
explicit Track/Subject assignments, reassignments and detachments. Re-ID proposals,
raw detections, tracking observations, geometry, visibility, behavioural events,
event approval and event identity are not changed.

Every operation requires explicit confirmation, a reviewer pseudonym, a reason,
and the latest shared Track revision. Original decisions remain in
`track_assignment_decisions`; compensations are separately appended to
`track_assignment_revisions`. The current link, revision increment and new
compensation commit atomically. IDs are historical scalar subject IDs, just as
in Phase 10.3. No fictional history is generated for a legacy preassigned Track
or for inherited assignments on a split/merge result.

## Stack semantics

Each Track has independent LIFO assignment undo/redo stacks. Replay orders original
decisions and compensations by their shared Track revision, not insertion time.
Gaps for metadata, box, state and archive/restore revisions do not invalidate the
assignment stacks. An original assignment after an undo clears the redo branch
but keeps its audit records. Replay validates the chain, target membership,
revision ordering, exact before/after values and agreement with the current
persisted subject before any assignment edit. The baseline is the first
original decision's previous Subject (possibly non-null). With no original
decisions there is no undo, regardless of the initial assignment.

Example:

| Step | Current Subject | Original or compensation |
| --- | --- | --- |
| Initial | none | No history |
| Assign | S1 | Original A |
| Reassign | S2 | Original B |
| Undo | S1 | Undo B |
| Undo | none | Undo A |
| Redo | S1 | Redo A |
| Reassign to S3 | S3 | New original C; invalidates redo of B |

No assignment operation changes existing event links, labels, annotations or
confidence. A non-null target must exist in the same project and be active; any
conflicting linked event, including rejected or pending events, prevents applying
the operation. A null target detaches without rewriting evidence. Archived or
consumed Tracks cannot be edited; their histories remain readable. Restoration
of an ordinary archived Track does not clear the assignment stack.

## Service API

Use the current application session factory; the examples use already-loaded
project, video and Track IDs and a researcher-approved review action:

```python
from src.database.connection import SessionLocal
from src.services import TrackAssignmentRevisionService

service = TrackAssignmentRevisionService(SessionLocal)
scope = (project_id, video_id, track_id)
status = service.stack_status(*scope)

# Only after the researcher explicitly approves this specific undo:
if status.editable and status.undo_target_id is not None:
    saved = service.apply(
        *scope,
        operation="undo",
        expected_revision=status.track_revision,
        confirmed=True,
        reviewer_id="R-01",
        reason="Researcher reviewed the prior assignment",
    )
    refreshed_track = service.get(*scope)

# A redo requires a fresh status/revision and separate explicit approval.
# Original decisions remain available independently:
originals = service.list_assignment_history(*scope, limit=100)
compensations = service.compensation_history(*scope, limit=100)
```

`stack_status()` exposes candidate decision IDs and the latest revision. This
is not a guarantee of editability against target Subject state or event evidence:
`apply()` revalidates everything. Both history methods are keyset-paginated by
`after_revision`, with a maximum page size of 1000, and return immutable snapshots.
For a stale revision reload and ask for confirmation again; never silently retry
a write on the user's behalf.

## Database

Migration `1072a1e00001` follows `1071a1e00001`. It adds a unique
(track_id, id) key to the original journal and creates the compensation table
with a same-Track composite foreign key to that original decision, uniqueness
per compensation revision, positive IDs, non-empty reviewer/reason and distinct
before/after values. No existing decision or link is rewritten on upgrade.
Track lock precedes any target Subject lock. Existing non-compensating assignment
service now checks replay integrity before writing. Legacy subject/Track
deletion protections continue to cover original decision references.

Apply the migration before using the updated code. An empty compensation
journal can be downgraded; a populated one intentionally blocks downgrade
rather than destroying history and leaving inconsistent links. Use a verified
database backup for recovery. Direct SQL/admin writes and project/video cascade
deletion remain outside the service-level enforcement model; the journal is
not cryptographically tamper-proof and the reviewer pseudonym is not
authenticated by this phase.

## Limitations and next work

Assignment replay currently reads the history of the selected Track into memory;
history paging is provided for inspection, not for bounded replay. This is an
independent assignment stack, not a global chronological undo engine. Lifecycle
and split/merge compensation, unified history, and GUI controls are not included
in this phase. No new dependencies or pretrained weights.


## Phase 10.7 Part 5 integration

See [Unified revision history](UNIFIED_REVISION_HISTORY.md) for the common read API and explicit domain-selected compensation gateway. Existing domain rules remain unchanged.
