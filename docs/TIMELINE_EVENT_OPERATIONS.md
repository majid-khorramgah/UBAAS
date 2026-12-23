# Timeline event operations — Phase 13.3

## Research workflow

- Load a project/video's current managed event revisions. Times are in source
  video seconds, not wall-clock seconds, inferred visibility, or frame indices.
- Events appear on Subject lanes, with separate Track-only and Unassigned
  lanes. Multiple simultaneous or touching events are placed in subrows.
  Shared events appear on every participant lane; their common event ID
  identifies one stored event, not multiple copies. Point events are diamonds.
- Filter by subject ID, behaviour code, or review status, zoom and scroll the
  time window, click an event or choose it from the unique event picker.
  Category colours come from the captured definition; borders indicate review
  status (pending amber, approved green, rejected red, selection highlighted).
  The selection information and picker expose the actual status in text.
- Click the timeline to request a seek; selecting an event requests a seek
  to its start. The standalone preview displays a playhead, not a video player.
- Drag an event body or point to propose a move; drag a visible duration edge
  to propose an individual start/end resize. Narrow or clipped intervals can
  be edited precisely using the operation and numeric timestamp fields.
  A move takes a new start and preserves duration (subject to normal floating
  point precision). A resize preserves the opposite endpoint. Zero-length
  duration, reversed, nonfinite, out-of-bounds and unchanged edits are rejected.
  Point events cannot be resized to durations in this tool.
- Dragging and the numeric form only propose changes. Enter researcher and
  reason, choose segment policy, then click **Save pending correction**.
  Operational events require explicit reconfirmation of their existing
  observed cues for the revised interval; the reason records this attestation.
  If evidence itself needs changing, use the full manual event editor.
- Segment policy defaults to keeping the current association; an invalid
  existing link blocks the write. Explicitly choose automatic conservative
  reassociation or Unassigned to change it. Automatic matching never clips
  an interval across boundaries or silently chooses among ambiguous segments.
- A successful correction records a new revision with old and new states,
  preserving identity, category definition, notes, confidence and operational
  evidence. Approved and rejected events return to pending. A stale revision,
  changed definition, unavailable identity, track reassignment, or interval
  outside the selected track fails closed; use the full event editor when
  identity or definition needs explicit correction.

## Architecture / host integration

`src.annotation.timeline`: immutable projections, operation commands,
interval validation and deterministic overlap lane packing. `TimelineService`
exposes `snapshot(project_id, video_id)` and `apply(TimelineEdit)` using the
existing managed event writer. The caller owns an outer transaction; an internal
savepoint protects the change. The service uses the managed advisory lock,
current revision check, selection/track/subject locks and category lock,
and verifies the complete captured definition before correction. It does not
write journal rows itself or create, approve or physically delete events.

`TimelineEditorPanel` is reusable PySide6: `set_snapshot`, `set_playhead`
(inbound updates without emitting seek), `seek_requested`, `save_requested`,
`reload_requested`, `saved` (after commit), `save_failed`.
The widget performs no DB transactions. Host must avoid calling
`saved` until the outer transaction commits. The preview has basic zoom,
scroll, filtering, selection, and drag preview; very short events may require
zoom or the unique picker for exact selection. All events are loaded locally;
virtualized multi-hour/high-density timelines, asynchronous work, accessibility
and graphical performance acceptance remain later GUI tasks.

## Run

```powershell
python -m scripts.demo_timeline_editor
```

This uses synthetic data, validates proposals, and never saves them. Live
mode requires both real IDs (example only, substitute your own test project):

```powershell
python -m scripts.demo_timeline_editor --project 1 --video 1
```

Live Save creates a pending correction on configured PostgreSQL. Test with
a disposable project; loading and filtering discard the unsaved proposal.
Unmanaged legacy events are not implicitly adopted or displayed.
Managed events without an identity are visible but require the full editor
before correction. Physical deletion is deliberately not provided, preserving
audit history; review/rejection (13.6) and revision recovery (13.7) are later
stages. Video synchronization and full workspace integration (18) are not yet
implemented. No new dependencies or database migrations.
