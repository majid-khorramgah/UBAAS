# Phase 13.1 — Subject and track selection

## Purpose

This phase supplies the reusable target-selection panel and backend contracts
for manual behavioural annotation. Selection is an explicit researcher
decision, not Re-ID confirmation, bounding-box editing, subject assignment
or event creation. It is intentionally separate from the final desktop main
window and playback integration.

| Mode | Output | Rule |
| --- | --- | --- |
| Subject | One subject ID, no track | Active pseudonymous project Subject, selected explicitly |
| Track | One track ID, existing subject ID if assigned | Active Track in this video whose inclusive stored interval contains the playhead |
| Multiple subjects | Canonical tuple of at least two distinct subject IDs; no primary subject/track | Explicit researcher membership selection for a future shared event |

Unassigned tracks remain unassigned (a track-only event is possible under
the existing domain). A linked archived or foreign subject makes its track
unavailable rather than silently dropping the link. Tracks outside the current
playhead interval, archived tracks and archived subjects are excluded.
Project Subject selection does **not** prove visibility or presence at a
timestamp; track interval inclusion is likewise **not** frame-level detection
or occlusion evidence. The researcher must inspect the video and confirm
observable evidence, especially SOCIAL/GROUP membership.

## Architecture

- `src/annotation/selection.py`: immutable context, choices, catalogue,
  selection mode/token, strict distinct membership and identity consistency.
- `src/services/annotation_selection_service.py`: caller-owned SQLAlchemy
  read catalogue, project/video/timestamp scoping, current-state
  revalidation, optional write-transaction locks and stale-target exception.
- `src/gui/annotation_selection.py`: embeddable PySide6 panel with explicit
  selection modes, clear/reload, existing subject-link display and
  `selection_changed` / `refresh_requested` signals.
- `scripts/demo_annotation_selection.py`: isolated runnable preview; defaults
  to synthetic data (no model, video or database required). Optional live
  catalogue only reads the existing database.

The catalogue is a read snapshot assembled by scoped queries, not a durable
reservation. No selection is automatically made when a catalogue is loaded.
Change of mode, candidate, context, playhead or catalogue refresh clears
the confirmed selection. A host should invalidate the displayed catalogue
as soon as playback/seeking changes context and supply a refreshed catalogue.
The standalone demo demonstrates explicit refresh, not video-player wiring.

## Use from a future annotation editor

```python
from src.annotation import SelectionContext, BehaviourEventDraft
from src.services import AnnotationSelectionService, BehaviourRevisionService
from src.database.connection import SessionLocal

# Read-only catalogue (short-lived session).
with SessionLocal() as session:
    catalog = AnnotationSelectionService(session).catalog(
        SelectionContext(project_id, video_id, timestamp))
    token = catalog.select_track(track_id)  # explicit researcher decision

# Later, once the researcher supplies event content:
with SessionLocal() as session, session.begin():
    resolved = AnnotationSelectionService(session).resolve(
        token, start_time=start, end_time=end, for_write=True)
    draft = BehaviourEventDraft(
        project_id, video_id, category_id, start, end,
        subject_id=resolved.subject_id, track_id=resolved.track_id)
    entry = BehaviourRevisionService(session).submit(
        draft, actor=researcher_id, reason="Observed in video")
```

For multiple-subject mode, use `resolved.participant_ids` to construct a
`MultiSubjectEventDraft` with proper operational evidence when required.
Do not place participant IDs in a scalar subject or track field. This example
is a handoff contract, not an event-editor UI. Phase 13.2 will implement
event creation/editing controls.

The service rechecks scope, availability, recorded assignment, subject/track
revision and captured metadata. A stale selection raises
`StaleAnnotationSelection`; do not silently substitute a new identity.
Validate both interval endpoints for a future event; a track selection
cannot be used beyond its recorded interval. For managed writes use
`for_write=True` inside the same short READ COMMITTED transaction as the
managed event write: per-video advisory lock, then Track and ordered Subject
row locks. Final annotation validation still belongs to the revision service.
Read-only resolve does not reserve anything, and a token is not an
authentication/authorization credential. Video metadata and catalogue edits
remain subject to existing domain rules; full locking of all catalogue,
project and video mutations is not introduced here.

No event, identity assignment, Re-ID approval, schema change, notes/confidence
editing, or timeline editing is performed by the panel.

## Run on Windows

Activate the existing environment. For a synthetic demo:

```powershell
python -m scripts.demo_annotation_selection
```

For a read-only live preview, substitute existing project/video IDs:

```powershell
python -m scripts.demo_annotation_selection --project 1 --video 1
```

Use the timestamp field and Load catalogue, or Reload. Use selection confirms
the target locally. The displayed IDs are research pseudonyms/IDs, not real
identity inference. No changes are committed by the preview.

## Verification

```powershell
python -m pytest tests/test_annotation_selection.py tests/test_annotation_selection_service.py tests/test_annotation_selection_view.py -q
python -m pytest tests/ -q -rs
```

No new dependency or migration. The Qt suite uses real offscreen widgets;
PostgreSQL tests use isolated synthetic projects and roll back. Tests cover
scope, time, archive filtering, assigned/unassigned subjects, distinct
membership, stale revisions/assignments, locked handoff into managed pending
events, clear/reload/mode changes and explicit application. See
[Phase 13.1 verification](verification/PHASE_13_1.md).
