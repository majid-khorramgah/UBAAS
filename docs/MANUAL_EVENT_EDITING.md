# Manual event creation and editing (Phase 13.2)

## Workflow

1. Load a project/video and playhead catalogue (Phase 13.1).
2. Explicitly apply a subject, track, or multiple identified subjects.
3. Choose an active versioned ethogram category. For SOCIAL/GROUP, enter the
   corresponding observed cues and observation. Proximity alone is not evidence.
4. Choose instantaneous (start equals end) or duration (end above start), seconds
   within the video and, when selected, the recorded track interval.
5. Choose automatic, explicit, or unassigned segment association. Automatic
   association uses existing conservative Phase 12.6 semantics.
6. Enter researcher and reason; optionally add basic notes and confidence.
7. Save a pending managed event. No approval or training eligibility is implied.
8. To edit, load a managed event and its current revision. Re-select identity
   explicitly. Select a current definition if the old one is unavailable or
   superseded; existing evidence, timing, notes, confidence and segment are
   loaded where possible. Saving records a correction, not an overwrite, and
   reopens the event as pending even when it was previously approved.

Sequential, overlapping and repeated behaviours are independent events. A
shared event has one record and multiple participants. Exclusivity/duplicate
findings are handled at the existing review gate; creation is not approval.

## API

`ManualEventRequest` is a detached, immutable command built from a
`SelectionToken`, versioned `EventCategoryChoice`, explicit `EventKind`,
timestamps, researcher, reason, segment policy and optional confidence, notes,
evidence and `EventEditTarget`. The latter carries project, video, event and
expected revision. The selection supplies the scope and identity; no independent
ID overrides are accepted.

`ManualEventService(session)` provides `categories(context)`,
`segments(context)`, `events(project_id, video_id)`, and `save(request)`.
The existing Phase 12.7 managed revision service is the only persistence path.
The write uses a savepoint, the managed video advisory lock (READ COMMITTED),
old/new Track locks in ascending order for corrections, current selection
revalidation and category row lock with definition/version verification.
Every mutation remains in the caller's transaction; commit or rollback in the
host. Reject stale tokens and revisions; do not retry automatically.
Legacy unmanaged events are not listed or automatically adopted.
The actor field is an audit label, not authentication.

## Desktop preview

From the repository root with the usual virtual environment:

```powershell
python -m scripts.demo_annotation_editor
```

This default preview uses synthetic choices and never writes to the database.
For actual managed events, explicitly provide valid existing IDs (replace
the example IDs with your own):

```powershell
python -m scripts.demo_annotation_editor --project 1 --video 1
```

Live mode opens normal configured PostgreSQL transactions. Save commits
pending events. Load/new actions discard the unsaved draft explicitly; edit
opens the saved event and requires a fresh identity selection. Use a disposable
research/test project for exploration. The preview does not have video
playback, timeline integration, deletion, advanced shortcuts, review approval,
undo/redo, authenticated accounts or the final desktop design system.
These are handled in later phases.

`EventEditorPanel` is a reusable Qt widget with `save_requested`,
`new_requested`, `set_context`, `set_selection`, `load_event`,
`saved` and `save_failed`. The host must call `saved` only after commit,
or `save_failed` on error. Keep DB sessions outside the widget.

## Dependencies and schema

No new dependencies or migrations. Existing PostgreSQL/Alembic head
1270a1e00001 and PySide6 apply. Use the existing single requirements.txt.
