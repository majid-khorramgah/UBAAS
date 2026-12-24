# Phase 18 — 40 independently verifiable implementation stages

This is the redesign plan, not an assertion of implementation. Start from
f124a785fa63185f49086b846ace9335a0229973. Each row is a separately versioned
increment; apply/test/commit/push sequentially, respecting the prior accepted
baseline and explicit prerequisites. Development continues on
`feature/phase18-redesign`; preserve `main` and `backup/phase18-legacy`.
No forced history rewrite.

| Phase | Feature | Minimum acceptance gate |
|---|---|---|
| 18.0 | Research Workflow & GUI Architecture | Pure workspace scope, modes and stale response tests; source audit and roadmap. |
| 18.1 | Database Isolation & Application Configuration | Fail-closed distinct test DB/storage, migration and unmodified production evidence, configure startup safely. |
| 18.2 | Professional GUI Design System | Original consistent light/dark/system theme, scalable typography, icons, contrast, keyboard focus and preferences. |
| 18.3 | Main Window & Dockable Workspace | PySide6 menus/toolbars/docks/status, layout save/reset, startup/close and error handling, responsive resize. |
| 18.4 | Project Management | Create/list/search/edit/archive/restore projects via UI; confirm destructive operations and protect dependent data. |
| 18.5 | Video Import & Media Management | Real media validation, browse/import/relink/rename metadata/archive, transactional cleanup and failure feedback. |
| 18.6 | Research Scope & Study Configuration | Select project/video/researcher via names, study context, permissions as appropriate, no manual IDs, dirty editor prompt. |
| 18.7 | Project Explorer & Research Data Browser | Scope-aware tree/tables/filter/select/navigation, no archived data as active, reload on change. |
| 18.8 | Advanced Video Playback & Navigation | Playback/seek/step/speed/time/frame/jump/loop range, real decoded frame, graceful failed/unsupported timing, native GUI check. |
| 18.9 | Interactive Video Canvas Pan & Zoom | Fit, cursor zoom, pan, reset, fullscreen, image/view inverse mappings, edge and high-DPI tests. |
| 18.10 | Interactive Selection & Bounding Box Editor | Draw/select/resize/move/delete with keys/mouse; original-pixel geometry, preview, scope/frame guards and undo integration hooks. |
| 18.11 | Overlay & Visualization | Independently toggle IDs, boxes, paths, states, proposals, labels and confidence; stable colors and correct transform. |
| 18.12 | Advanced Canvas Tools & Multi-view | Magnifier/crop preview/rulers, multiple views kept correctly scoped, no false time synchronization; accessible controls. |
| 18.13 | Interactive Subject Management | New/existing/unassigned identity selection, edit/archive/restore, explicit revision-aware assignment. |
| 18.14 | Dynamic Track Lifecycle | Start/End on displayed frames, first/final geometry, confirmed entry/exit/lost states, split/merge, conflict history; atomic actions. |
| 18.15 | Manual Tracking & Keyframe Interpolation | Keyframe correction/undo, reviewed interpolation preview, gaps/occlusions not silently filled, persistent geometry provenance. |
| 18.16 | Trajectory & Entry/Exit Editor | Inspect/edit/recover trajectory points/endpoints with observed-vs-inferred distinction; multiple tracks. |
| 18.17 | Spatial Regions & Camera Calibration | Editable regions/segments, calibration reference and revisions, validated coordinates/units, invalid cases blocked. |
| 18.18 | Ethogram & Behaviour Management | Add/edit/archive/restore definitions, shortcuts/colors/dimensions, versioned rules and distinct social/group criteria. |
| 18.19 | Dynamic Behaviour Annotation | Point and duration events, independent Start/Stop per behaviour/selection, repeated and overlapping labels, participants/notes/confidence; correction/undo. |
| 18.20 | Interactive Multi-track Timeline | Rows for tracks/behaviour lanes, concurrency, drag/trim/split/navigation/zoom, safe revision operations and accessible shortcuts. |
| 18.21 | Annotation Review & Quality Control | Pending/approve/reject/correct, validation, batch operations, auditable revisions and undo/redo; train eligibility does not bypass audits. |
| 18.22 | AI Model & Device Configuration | Browse trusted local weights, verify SHA256, CPU/GPU compatibility, capability checks, no hidden downloads. |
| 18.23 | Interactive YOLO Detection | Single-frame and range inference, progress/cancel/error, separate proposed overlays with run/source provenance. |
| 18.24 | Automatic & Semi-Automatic Tracking | Start from chosen ROI or range; ByteTrack/BoT-SORT, lost/occluded states, reviewed outcome and suggested research tracks. |
| 18.25 | Re-ID & Identity Recovery | OSNet profiles, candidates/evidence/accept/reject/skip, reappearance and consistency tests; explicit assignment only. |
| 18.26 | Pose & Behaviour Recognition | Pose and validated model adapters, missing/ambiguous keypoints, multi-label temporal proposals and provenance; no fabricated group inference. |
| 18.27 | Unified Working Modes | Manual, assisted, automated in one workspace; switch safely with drafts/job prompts, same validation and correction services. |
| 18.28 | AI Prediction Review | Inspect/change/accept/reject/uncertain/skip, link source run and authoritative revision; no automatic scientific approval. |
| 18.29 | Active Learning | Uncertainty/diversity/importance queue, approved-label eligibility, versions and feedback persistence, exact scope and audit. |
| 18.30 | Dataset Builder | Approved extraction, clip/pose preparation, splits/leakage/distribution, versions and exports, source hash checks. |
| 18.31 | Model Training | Explicit real training configuration and data partitions, CPU/GPU limits, progress/cancel/checkpoints and evaluation plans; no synthetic-as-real claims. |
| 18.32 | MLflow | Log research run metadata, parameters, metrics, artifact hashes and local tracking URI; accessible run browser; MLflow is not inference. |
| 18.33 | Evaluation, Approval & Versioning | Per-class metrics/model comparisons, persistent registry, evidence-backed promotion, rollback controls and audit. |
| 18.34 | Analytics Dashboard | Approved scoped frequency/duration, subject and temporal/spatial/social views, valid denominators, filters and drill-down. |
| 18.35 | Heatmaps & Professional Plots | Bounded heatmaps/plots, legends/units/exposure limitations, calibration awareness and publication exports. |
| 18.36 | Research Reports & Export | CSV/XLSX/JSON and figure/report exports as supported, provenance and validity audits, scope/overwrite controls. |
| 18.37 | Settings, Backup, Recovery & Help | Theme/layout/formats/model/storage settings, safe backup/restore preview and confirmation, no overlapping test data, embedded guided help. |
| 18.38 | Performance, Background Jobs & Integration | Bounded queues, resource lifetime, cancellation/stale callbacks, crash recovery, long-video and native responsiveness stress tests. |
| 18.39 | Complete GUI Validation & End-to-End Acceptance | Real video workflows in all modes, multi-event editing, save/reopen, dataset/review/cancel/export recovery, native platform smoke, full regression/evidence; release readiness decision. |

## Delivery contract

Each completed stage ZIP includes:
- `files/`: incremental complete changed/new files at their real repository paths;
- `changes.patch`: reviewable Git diff;
- `manifest.json`: base identity and pre/post hashes, migrations/dependencies,
  test evidence and acceptance scope;
- guarded apply tool and package README with Windows instructions;
- appended repository README, CHANGELOG, DEVELOPMENT_LOG (retain prior history),
  feature documentation and `docs/verification/PHASE_<id>.md`;
- automated tests plus researcher-readable manual acceptance once GUI exists.

No requirement that all 40 stages fit a single giant patch. Later stages depend
on the accepted code and test results of earlier stages. Packaging into Windows
EXE and supported Linux distributions (and possible macOS builds) follows
platform-specific build/signing/runtime/installer acceptance; a cross-platform
Qt codebase alone does not guarantee equivalent native builds.
