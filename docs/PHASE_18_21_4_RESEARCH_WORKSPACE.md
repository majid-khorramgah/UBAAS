# Phase 18.21.4 — Cumulative correction candidate

This revision builds on the actual Phase 18.21 base archive and complete 18.21.3
package. It is an additional correction increment, **not final closure of FIX-001–148**.
No new migration, external service, model download, or package dependency is introduced.

## Researcher workflow

- **Ethogram**: use Import definitions to load CSV, Excel or canonical JSON.
  For custom spreadsheet headers a mapping dialog opens; assign all four
  required fields (code, name, definition, dimension), map optional fields
  or explicitly ignore source columns. Formula cells and malformed rows
  are refused. Select valid rows, choose conflict policy, and enter a reason.
  All selected definitions are written in one transaction. Browse / export
  checked definitions opens a filterable, sortable catalogue; checked rows
  persist across filters. Export only definition metadata. Include parent
  definitions when transferring to a project that lacks those definitions.
- **Subjects**: Attributes opens a typed scalar table. Bulk attributes allows
  explicit per-field patches for up to 100 active displayed identities. All
  existing unrelated attributes are retained; null is a value and remove is
  an explicit action. Any stale revision or invalid field blocks the batch.
  Each changed subject gets a separate audit decision in the same transaction.
- **Research / Timeline**: select a duration, seek to a frame strictly inside
  the event, then choose Split selected duration at playhead from the menu
  or right-click. Both intervals become pending; first retains original ID
  and prior history, second is new with source ID/revision in journal reason.
  This conservative operation does not split shared/operational events or
  rejected events. It does not merge or delete events. It is not a two-event
  topology journal or a single-command grouped undo.
- Same-video timeline refresh retains view, filters, selected event (if still
  visible), and playhead. A new snapshot discards unsaved transient gestures
  instead of silently resubmitting stale event data.
- **Overlays**: Active behaviour labels now include explicitly assigned
  subject-level and shared participant events at the current frame in addition
  to track-specific events. Actual pending/approved state is displayed;
  rejected events are not active labels. No appearance inference.
- **Review**: use previous/next and approve-and-advance to follow the visible
  queue. Analysis > Research quality findings now supports combined filters,
  complete/filtered counts and CSV export. Diagnostic findings are not approval.
- **Edit > Keyboard shortcuts**: all keyframe panel operations are now
  registered commands, including edit, correction, restore, revision history,
  undo/redo and batch review. Geometry correction prompts for a real reason.
- **View > Time display preferences**: select seconds or HH:MM:SS with 0–6
  decimal places. Frame numbers remain visible. Stored timestamps are unchanged.
- **Annotation > Open Ethogram editor** brings the project editor forward.

## Preserved safety boundaries

The previously shipped source and tests remain cumulative. No physical video
deletion, nonempty catalogue cascade, automatic Re-ID acceptance, unapproved
training eligibility, or destructive historical rewrite is introduced.
Subject identity is explicitly assigned and scoped; track evidence is not
silently reclassified. Full manual/assisted/automatic modes are not certified.

## Remaining work

The 148-item matrix is authoritative for item-level scope and evidence.
Open items include nonempty catalogue deletion/recovery policy, multiple
viewports and synchronization, appearance-based OSNet proposals, calibrated
trajectory UI, geometry-aware split/merge, protected endpoint corrections,
event archive/restore and merge, global chronological undo/redo, persistent
creation-lane and unified draft/form state, timeline virtualization and native
long-video latency, and final integrated acceptance. Data management and model
features from later Phase 18 steps remain separate. Existing partial
implementations are not relabeled final.
