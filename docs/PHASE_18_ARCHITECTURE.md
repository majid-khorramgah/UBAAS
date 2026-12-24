# Phase 18.0 — Video-first research workflow and GUI architecture

## Scope and evidence

Base: Git archive comment `f124a785fa63185f49086b846ace9335a0229973` (Phase 17.8).
The inspected archive has 199 Python source files under src, 160 test modules,
and 34 Python scripts. The existing `main.py` is a console bootstrap, not an
integrated desktop window. The existing GUI widgets and research services are
valuable and must be integrated, not replaced indiscriminately.

**Delivered in 18.0:** framework-independent, in-memory workspace controller,
immutable scope and frame contexts, explicit working modes, stale callback
protection, integration with the existing annotation selection contract, 39
database-independent tests, a synthetic demonstration and the roadmap.
No new migration, dependency, Qt application, model inference, or database write.
No production feature is considered complete merely because a backend module exists.

## User workflow (target)

1. Launch the desktop application. Create or open a project, choose researcher
   identity and study settings, import real media, and select a registered video.
2. The selected project/video and decoded frame appear automatically in the
   workspace; no numeric-ID entry or PowerShell is necessary for researchers.
3. Pause on the first visible frame. Choose New Track/Start. Draw a rectangle
   around a person; confirm a new or existing subject, or keep the track unassigned.
   Capture the displayed frame number, video time and original-image coordinates.
4. Follow the person manually using keyframes, request assisted tracking from an
   approved local model, or submit the video/range for automatic proposal generation.
   Review the result; correct, split, merge, or mark occlusion/lost observations.
5. On the final observed frame mark End Track/Exit if actually observed; distinguish
   leaving the scene, occlusion, lost detection, and the video ending. Retain the
   last observed frame/time/position and do not invent an exit location.
6. On that same track manage independent behaviour lanes. Example: Sitting from
   0–12 s, Walking from 12–30 s and Phone use from 20–28 s. Walking and Phone use
   can coexist when definitions allow; social/group events may have multiple
   explicit participants. Instantaneous events are also supported. No assumption
   that unlabelled time means absence. Times and participants are editable.
7. Review evidence, notes, confidence and revisions. Only service-approved
   annotations may enter the approved-label extraction pipeline, and additional
   quality/leakage checks remain necessary.
8. Build and version datasets, run selected training/evaluation jobs, inspect
   MLflow logs, compare versions and promote eligible models with explicit approval.
9. Produce descriptive statistics, trajectories, calibrated movement, heatmaps,
   plots and reproducible exports. Manage settings, help, backups and recovery
   inside the application.

All user-visible capabilities in this list are target acceptance scenarios for
later subphases, not claims that 18.0 already implements them.

## Research data semantics

- **Subject** is the researcher-managed identity, scoped to a project. A detection,
  tracker ID or bounding box alone is not a subject. Reappearance after departure
  may produce a different track linked to the same subject after explicit review.
- **Research Track** is a video-scoped interval with geometry observations and
  optional subject assignment; distinguish it from algorithm tracker IDs/runs.
  Multiple track fragments may share a subject after valid reviewed assignment.
- Geometry persists in original video pixels (XYXY), not screen pixels. View
  pan/zoom, fit-to-window, fullscreen and high-DPI scaling only affect transforms.
  New/edited boxes validate frame bounds, dimensions and track interval. Interpolation
  and inferred geometry must retain source/provenance and be reviewable.
- For constant-frame-rate video (CFR), displayed frame index n is zero-based;
  time = n/fps, duration = frame_count/fps, and the last displayable frame is
  frame_count−1. Variable frame rate (VFR) requires timestamp-aware decoding and
  must not be silently treated as precise CFR. Actual metadata/file identity must
  be verified by the media adapter. The current base uses OpenCV nominal fps.
- Track start/end refer to observed frame time and existing service interval rules.
  Behaviour duration events use half-open [start,end); point events start=end.
  Do not equate last frame timestamp with the exclusive media duration.
- Ethogram code/definition version, dimensional and explicit exclusive group
  rules govern conflicts; different dimensions are not inherently exclusive.
  SOCIAL and GROUP operational definitions and evidence are retained.
- Trajectory centre points and calibrated ground contacts are different data.
  Do not compute metric distance from uncalibrated pixels; record calibration
  version, gaps and coordinate frame.
- Archive/recover research entities and use append-only revision services;
  any permanent deletion or export has explicit scope, permission and confirmation.

## Architecture and responsibility boundaries

```text
PySide6 shell / docks / video canvas / timeline / dialogs
             | commands, selection, progress, errors
Workspace controller + feature-specific presenters (GUI thread)
             | scoped DTOs, revision checks, explicit requests
Application adapters / background-job coordinator
             | service calls, immutable results, transaction boundaries
Existing services / domain modules / repositories
             | SQLAlchemy session per operation or existing service contract
PostgreSQL + media storage / reviewed local model artifacts
```

- Qt widgets render state and emit intents, not SQL or inference commands directly.
  Preserve focus, keyboard navigation, accessibility, theme settings and dock layout.
- One controller per workspace. Views use its immutable state. The selected
  project/video is the only active research scope. Opening another video/project
  clears dependent selection and frame state; no default first-subject selection.
- Controller and Qt widgets stay on the GUI thread. Background decoders, inference,
  exports, backup and training own their resources and return immutable scoped
  results. Queued signals marshal results back. A ticket is process-local and
  must be returned as the same object. Job cancellation and resource disposal
  remain the responsibility of adapters; rejection of a stale response is not
  cancellation or undo of a job.
- Read visible scope and displayed frame, not slider target or next capture index.
  Disable geometry and event editing until decode succeeds. Display update and
  controller completion belong to one GUI-thread callback; on render/decoder
  failure invalidate/clear the frame. Never complete without actual pixels.
- Never pass live ORM objects/sessions across threads. Respect existing services
  that own their transactions vs services requiring caller-owned session/commit.
  Re-read revision tokens before actions; surface conflicts and reload. The
  workspace generation is NOT a database revision or authorization.
- Manual, semi-automatic, automatic modes share the same data/validation services.
  A mode toggle is not consent to launch a job or approve a model/event.
  Predictions/live tracking outputs remain proposals, with identifiable model,
  run, frame range, errors, confidence and review status. Never equate model
  confidence to human confirmation.
- Multi-service write operations such as first rectangle + track creation must
  be made atomic by a later command facade/transaction design. Existing track
  and box services commit separately; do not fake atomicity by chaining them.
- Use DB isolation (18.1) before running tests touching SQL or media. Fail closed
  when test target is missing/unsafe; test storage and DB distinct from normal
  project and CVAT. Do not repair mixed schema using alembic stamp.
- Video reader ownership, play/pause scheduling, VFR capability, transform math,
  dirty editor/close confirmation, long-running work progress and cancellation
  are later implementation stages. Proposals must not overwrite approved data.

## Implemented controller API

Module: `src.gui.workspace`. No Qt, OpenCV, dotenv, DB, or ML imports required.
The existing `src.annotation.selection.SelectionToken` contract is reused.

| Operation | Contract |
|---|---|
| `select_project(id or None)` | Scope selection intent from validated catalogue; clears video/frame/selection. Adapter performs real existence/access checks. |
| `request_video(id)` | Creates ticket and clears old scope; adapter looks up media inside project and opens decoder. |
| `complete_video(ticket, scope)` | Only current ticket and exact ids; accepts verified CFR metadata, no implicit decoded frame. |
| `fail_video(ticket)`, `close_video()` | Explicit failure/close; old ticket rejected. |
| `request_frame(index)` | Validates range, clears frame-ready state; latest request wins. |
| `complete_frame(ticket, actual_frame_index)` | Exact issued ticket/frame; only after successful decode, before display in same GUI callback. |
| `fail_frame(ticket)` | No frame available until retry. |
| `capture_context()` | Capture displayed frame, scope, mode and generation for context-sensitive work. |
| `require_current(context)` | Reject changed scope/frame/mode/selection generation or foreign controller; returns existing SelectionContext. |
| `apply_selection(context, token)` | Explicit matching context and service-derived token; does not assign a subject. |
| `clear_selection()`, `invalidate_research_snapshot()` | Clear selection and invalidate previously captured contexts after refresh or edit. |
| `set_mode(WorkingMode)` | Change UI workflow; clear selection and stale dialogs, not a model job or approval. Pending decoder tickets for the same scope may complete. |

The scope and token values are not proof of repository ownership or current
revision. Domain adapters must resolve them with existing services. In particular,
a new context must be captured after applying a selection, because that transition
advances generation. Clearing selection while seeking is intentionally conservative;
a future presenter can refresh and explicitly reselect a still-valid track
without treating the old token as fresh. Multiple currently open behaviour
drafts will have independent, video/track-revision scoped context, not one global
start/end variable. Draft handling is deferred to 18.19.

## Backward compatibility

No existing research service or schema changes in this phase. Existing widget
tests must remain meaningful, not be removed to make acceptance green.
Keep application launch and CLI behaviour unchanged until the shell stage.
Phase 18.0 does not change `main.py`, dependency spec, DB config or Alembic files.
Do not copy legacy Phase 18 patches onto the redesign branch without review.
Use only the sequential redesign packages from the accepted preceding commit.

See [source audit](PHASE_18_SOURCE_AUDIT.md), [40-stage roadmap](PHASE_18_ROADMAP.md),
[developer verification](verification/PHASE_18_0.md) and
[Persian researcher workflow](PHASE_18_WORKFLOW_FA.md).
