# Phase 11.6 — Trajectory Revision and Recovery

Trajectory history is an append-only journal at the service layer. Researcher-approved
point edits from 11.5 are preserved; recovery creates a new revision rather than
overwriting older history, rolling back a database transaction already committed,
or changing raw detector/tracker or bounding-box evidence.

## Version semantics

- A version belongs to exactly one project/video/Track and its stored trajectory.
- The history reader uses a repeatable-read, read-only snapshot. Each entry describes
  a trajectory revision, its Track revision, operation, reviewer, reason, target
  revision (recovery only), and immutable before/after point snapshots.
- The earliest recoverable revision is the baseline immediately before the recorded
  contiguous history (or the current revision when no history exists). Legacy data
  remains unchanged; no invented creation or earlier history is generated. Revision
  zero is available only when recorded history reconstructs an empty initial state.
- Preview reconstructs the target from current rows by replaying the journal
  backwards, verifies revision continuity, point identities, operation transitions,
  provenance references, and the recovered values in recorded recovery rows.
  It provides historical points and proposed changes separately. Preview never writes.
- On recovery, every changed point increments its local revision; all changed points
  share one new trajectory revision and one new Track revision. Points that did not
  yet exist at the target are logically deactivated, never physically removed; their
  frame reservations and history remain. Previously deleted points can be reactivated,
  or an old deletion restored. Inactive tombstones therefore need not be identical
  to a historical set that lacked the points. Frame number and timestamp are immutable.
- Recovering a later historical version after recovering an older one implements
  compensating redo; recovering an earlier one implements compensating undo.
  No implicit stack, destructive rewind, automatic policy, or final GUI toolbar is
  implemented here. A no-op recovery is rejected.
- Recovery is explicit, scoped, and atomic: lock Track, trajectory, then points in
  stable order; validate all expected revisions, approval, geometry and source
  evidence before applying changes. Archived/consumed Track writes are rejected.
  Historical approved box revisions can be reused even if a newer box is current.
  Raw data and identity links stay unchanged. Current video/Track bounds still apply.
- The service reads bounded histories (10,000 points / 100,000 journal rows per
  trajectory); oversized requests fail explicitly, including recovery that would
  exceed the journal bound. This is a conservative in-memory implementation,
  not a paginated archival history store. Existing 11.5 edit limits are unchanged.
- The checks cannot prove that a DBA never removed an oldest prefix of history or
  rewrote all mutually consistent snapshots. Direct SQL access is not a tamper-proof
  audit mechanism. Retain normal database access controls/backups.

## API

```python
from src.database.connection import SessionLocal
from src.services import TrajectoryRevisionService

service = TrajectoryRevisionService(SessionLocal)
scope = (project_id, video_id, track_id)  # real database identifiers
history = service.history(*scope)
# Select an earlier available revision after inspecting history.entries.
target = history.earliest_revision
preview = service.preview(*scope, target_revision=target)
# Render preview.target_points and preview.changes for researcher review.
# Only when confirmed:
result = service.recover(
    *scope,
    target_revision=preview.target_revision,
    expected_track_revision=preview.track_revision,
    expected_trajectory_revision=preview.trajectory_revision,
    confirmed=True,
    reviewer_id="R01",
    reason="Restore reviewed trajectory version",
)
# Reload stored visualization from the service. Result contains changed points.
# To redo, preview the former revision (preview.trajectory_revision) against
# the latest state, then ask for separate explicit approval.
```

Conflict or invalid source/geometry requires reloading/reviewing. Never silently
refresh tokens and retry an approved stale recovery. The existing Qt view may
consume these snapshots through a future review panel; this service does not
write from Qt event handlers.

## Schema

Migration 1160a1e00001 extends trajectory_point_revisions:
- operation recover
- nullable recovered_from_revision, required on recovery and strictly less than
  the new trajectory revision
- existing create/move/delete/restore rows keep NULL; old snapshots are unchanged.

Downgrade is allowed only if no recovery rows exist and retains previous journal
entries. The same cascade policy as 11.5 remains; project deletion is not an
audit-preserving operation. No new dependencies or checkpoint changes.

Next: Phase 11.7 — Calibration-aware movement analysis.
