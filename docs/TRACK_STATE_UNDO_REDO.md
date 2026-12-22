# Track state undo/redo (10.7 Part 2)

`TrackStateRevisionService.apply` accepts project, video and track IDs, operation
(`undo` or `redo`), expected Track revision, explicit confirmation, reviewer ID
and reason. The service locks the Track and appends a compensation in the same
transaction as the revision increment. Original decisions remain immutable.
`TrackStateService.at_time` resolves the latest still-active original decision
covering the inclusive timestamp, separately for each dimension. No decision
returns None, not an inferred unknown. Undo restores overlapping prior decisions
without manufacturing intervals. Redo restores the original precedence.

The stack is per Track, shared across visibility and identity dimensions, and
only covers state decisions. A new state decision clears the redo branch;
other edits do not clear it. All writes require the current Track revision.
`history` lists original decisions; `compensation_history` lists compensations.
Merge by track_revision for audit. Archived/consumed tracks cannot be edited.
Existing split/merge and interval guards remain conservative even for undone
states. Replay loads the full Track state history; large histories are not yet
benchmarked. Assignment, lifecycle and split/merge undo and global undo are
outside this package. No raw tracking or Subject ID changes are performed.

Migration 1071a1e00001 follows 1070a1e00001; downgrade refuses if compensation
history exists. PostgreSQL integration and full regression require local verification.


## Phase 10.7 Part 5 integration

See [Unified revision history](UNIFIED_REVISION_HISTORY.md) for the common read API and explicit domain-selected compensation gateway. Existing domain rules remain unchanged.
