# UBAAS Development Log

## Purpose

Record engineering milestones, tests, architecture decisions, limitations,
research implications and acceptance gates as development proceeds. Behaviour
recognition remains the first research priority.

## 2026-12-20 — Phase 6.2.1 baseline (user-reported)

- Full test suite: **221 passed in 49.26 seconds**, reported from Windows.
- Uploaded repository snapshot inspected: detection architecture and
  `YOLODetectorConfig` present; YOLO adapter absent.
- The 23-phase engineering roadmap is included in README Section 29.
- No independent full-suite rerun of this baseline was performed here.

## 2026-12-20 — Phase 6.2.2 YOLO Detector Implementation

- Implemented `YOLODetector` using the existing interface and service.
- Retained generic models and configuration defaults; added optional
  dependency declaration and lazy backend loading.
- Required a trusted local `.pt` checkpoint; no implicit weight download.
- Preserved source frame metadata and validated result geometry and classes.
- Added `docs/DETECTION.md`, `CHANGELOG.md` and an append-only README update.
- Database/GUI: unchanged; no migration.
- Source data and model weights: unchanged and not included in the update.

### Verification

- Environment: Python 3.12.16, NumPy 2.3.5, pytest 9.2.0 (Linux workspace).
- Existing detection and YOLO configuration tests: 140 passed.
- New adapter tests: 29 passed.
- Combined detection and YOLO tests: **169 passed**.
- No Ultralytics/PyTorch or real checkpoint was present; predictions in the
  adapter tests were simulated. Full PostgreSQL-dependent suite and Windows
  execution have not been independently verified in this workspace.
- A pytest plugin emitted a deprecation warning; no test failed in the tested subset.

### Acceptance gate

Implementation and mock-backed tests are complete in the review workspace;
install the update in the Windows repository and rerun the complete test suite.
Expected count if unchanged: 221 + 29 = 250. Record the actual result, and
commit only after successful regression testing. Do not label real inference
or scientific validation as complete until actually tested.

Next: Phase 6.2.3 — YOLO Integration Testing (trusted real checkpoint, CPU
smoke test and supported accelerator checks, video-frame workflow).

## Definition of Done

For every subsequent stage record applicable implementation, automated tests,
full regression results, technical and research documentation, dependency or
migration changes, data integrity/privacy, known limitations, and acceptance
criteria. A software test result is not proof of scientific validity. Record
commit history and keep prior approved research data traceable.

## 2026-12-20 — Phase 6.2.3 YOLO Integration Testing

- Implemented `scripts/run_yolo_smoke.py`, using the actual detector service and existing video engine.
- Added `tests/test_yolo_integration.py`, a reproducible installation and test guide, and real diagnostic JSON reports.
- No database migration or changes to the existing YOLO adapter, video engine or source media.

### Verification

- 11 deterministic tests passed; 2 real-backend tests skipped with no checkpoint opt-in.
- Downloaded the official YOLO11n checkpoint to temporary storage; SHA-256 `0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1`.
- Linux CPU, Python 3.12.16, Ultralytics 8.4.250, torch 2.16.0+cpu, torchvision 0.29.2+cpu, NumPy 2.3.5, OpenCV 4.14.0.
- All 13 new tests passed with checkpoint/sample opt-in; combined Detection/YOLO tests: 182 passed in 3.07 s.
- Relevant combined detection and independent video tests: **239 passed in 3.67 s**.
- Real CLI: 4 person detections on the upstream sample image; 4 observations each at source indices 0, 2, 4 of a generated 10 FPS constant-frame-rate video.
- Result JSON retained under `docs/verification/`. No checkpoint or source video is distributed.

### Acceptance gate and limits

- Confirm the full local Windows test suite; GPU, actual diverse urban footage and PostgreSQL regression were not tested in this review.
- No model accuracy claim; observations are not unique people or approved labels. Existing video timestamps are nominal frame index divided by FPS, not verified VFR PTS.
- Existing adapter `half` parameter caused a nonfatal upstream deprecation warning.
- Next: Phase 6.3 — Detection Data Management and Evaluation.
