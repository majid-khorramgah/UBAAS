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

## 2026-12-20 — Phase 6.3.1 Detection Database Architecture

### Confirmed preceding milestone

The user reported **263 passed in 18.12 s** on Windows at the end of Phase 6.2.3,
including the real-model opt-in tests. This is the new confirmed user baseline.

### Implementation

- Reviewed existing SQLAlchemy models, core migration and video relationships.
- Added `DetectionRun`, `DetectionFrame` and `DetectionRecord`; raw predictions remain separate from Track, Subject and approved annotations.
- Added `30b6c3d00101_add_detection_schema.py`; the previous migration is unchanged.
- Used bigint PKs for growing detection tables, explicit version/configuration metadata, finite-number checks, JSONB only for flexible metadata and FK cascades.
- Kept bounding-box coordinates inline with the raw observation; parent-frame bounds validation is intentionally required in the next repository.
- The user's single-requirements policy is now reflected in `requirements.txt`, docs and detector dependency message. No new runtime package needed.

### Actual verification

- Isolated Linux test database: PostgreSQL 16.2 UTF-8. Existing core row preserved when upgrading/downgrading/re-upgrading; no schema drift reported by `alembic check`.
- 42 new PostgreSQL schema tests: **42 passed in 0.66 s**.
- Full test suite: **305 passed in 4.97 s** using PostgreSQL and real YOLO11n CPU opt-in.
- Environment: Python 3.12.16, SQLAlchemy 2.1.10, Alembic 1.20.1, psycopg 3.3.10, pytest 9.2.0, NumPy 2.3.5, OpenCV 4.14.0, Ultralytics 8.4.250, torch 2.16.0+cpu, torchvision 0.29.2+cpu. The isolated PostgreSQL server was for review only; the project continues using the user's existing Docker PostgreSQL.
- Tested checkpoint: official YOLO11n hash `0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1`.

### Acceptance / next

Run the supplied migration once on the user's actual development database (backup first), verify current revision and rerun full tests locally. No GPU or user's real research database was tested in the review environment. Migration downgrade deletes new detection data. No production writes from inference are implemented yet. Next: **6.3.2 Detection Repository**.

## Phase 6.3.2 — Detection Repository (2026-12-20)

### Implementation

- Implemented the repository against the existing DetectionRun, DetectionFrame and DetectionRecord ORM models and immutable detection-domain results.
- Run creation snapshots metadata; persistence verifies model, frame geometry, source dimensions when known, and nominal-FPS timestamp consistency; PTS/provided timestamps are retained as supplied.
- Per-frame savepoint and parent run row lock ensure transactional writes; duplicate frames and terminal run appends are rejected. Caller owns commit/rollback. Raw observations are not approved data.
- Added run-scoped queries with inclusive frame/time bounds, confidence/class filters, pagination, and domain-result reconstruction.
- No new dependency or migration; existing revision 30b6c3d00101 remains head.

### Actual verification

- User-reported prior Windows suite: 305 passed in 29.12 s.
- Disposable PostgreSQL 16.2 database: upgraded existing migrations and checked schema drift; no new upgrade operations.
- New repository suite: **52 passed in 1.84 s**. A deliberate child insert CHECK failure verified complete frame rollback and continued use of the caller transaction.
- Complete suite with genuine YOLO11n CPU checkpoint/sample: **357 passed in 8.64 s**.
- No access to the user's actual research database; Windows acceptance, GPU, PTS reconstruction and multi-writer performance are not verified in this review.

### Acceptance / next

Run Alembic current/check and repository/full test suites against the existing migrated development database. See docs/DETECTION_REPOSITORY.md. Next: **6.3.3 Detection Persistence Service**.

## Phase 6.3.3 — Detection Persistence Service (2026-12-21)

### Implementation

- Added DetectionPersistenceService using fresh caller-configured session factories and explicit commit/rollback per operation.
- Added pending/running/completed/failed/cancelled state handling with UTC lifecycle timestamps and parent row locking; no terminal run edits through the service.
- Added bounded atomic batch persistence (default 128 results); failed batch rollback does not erase prior commits. Added single-statement summary with frame/detection/empty counts, detector processing time and maximum frame index.
- Added generic provenance and YOLO capture helper (streaming local SHA-256, actual normalized configuration, installed package versions, supplied runtime details).
- Added managed run context with explicit cancellation, error propagation and terminal-state uncertainty note if finalization also fails. No schema expansion for error text or automatic recovery.
- No schema, migration, Docker or requirements changes. Inference and source decoding are still caller tasks; next pipeline connects them.

### Actual verification

- User-reported prior Windows suite: 357 passed in 36.08 s.
- Temporary isolated PostgreSQL 16.2 UTF-8 database, existing migrations applied; Alembic check reported no new upgrade operations.
- New tests: **44 passed in 3.61 s** (including genuine checkpoint persistence); whole project: **401 passed in 5.78 s**.
- Verified run state, batch atomicity, preservation of earlier commits, concurrency of duplicate writes and terminal transition, progress, provenance hashes and full result reconstruction from a real YOLO11n CPU inference on a generated one-frame video.
- Real checkpoint SHA-256: 0ebbc80d4a7680d14987a577cd21342b65ecfd94632bd9a8da63ae6417644ee1.
- Windows/GPU for this phase, actual VFR timing, production throughput and abrupt-crash recovery remain unverified. Service tests create and clean up their own committed test projects; use a dedicated development/test database.

### Acceptance / next

Run current/check, provenance/service tests and complete regression with the same prior YOLO opt-in. See docs/DETECTION_PERSISTENCE_SERVICE.md. Next: **6.3.4 Video Detection Pipeline**.

## Phase 6.3.4 — Video Detection Pipeline (2026-12-21)

### Implementation

- Implemented synchronous VideoDetectionPipeline using actual imported Video.file_path, existing playback engine, DetectionService and persistence service.
- Added frame range/relative stride/cap, validation against imported metadata, lazy selection, original indices and explicitly nominal-FPS timestamps. No VFR PTS reconstruction.
- Hash actual source, capture model provenance and selection configuration, use bounded batches; report committed progress only. Failed or cancelled runs retain prior committed data.
- Added generic API, YOLO convenience entry point and explicit database-writing CLI with JSON report.
- No new migration, dependency or Docker change; source bytes and GUI unchanged. Background worker, crash recovery and evaluation are subsequent work.

### Actual verification

- User-reported Windows regression at 6.3.3: 401 passed in 73.23 s.
- Disposable PostgreSQL 16.2 UTF-8 test database with existing migrations; Alembic check found no new upgrade operations.
- New pipeline suite: **43 passed in 4.51 s**. Complete regression: **444 passed in 7.15 s** with real YOLO11n CPU checkpoint/sample opt-in.
- Real pipeline test: generated five-frame video, inferred frames 0, 2, 4, verified nominal timestamps 0, 0.2, 0.4, two batch commits, persisted raw results and SHA-256 provenance.
- Deterministic tests covered selection, progress, source/decoder mismatches, cancellation, rollback, cleanup and CLI paths. CLI help also executed successfully.
- Test projects use committed fixtures with per-project cleanup. Dedicated development/test database required; production data, Windows phase acceptance, VFR, GPU and long video throughput not verified in review.

### Acceptance / next

Run Alembic current/check, pipeline-specific and full regression; optional CLI smoke on a known imported test video as documented in docs/VIDEO_DETECTION_PIPELINE.md. Next: **6.3.5 Detection Evaluation**.

## Phase 6.3.5 — Detection Evaluation (2026-12-21)

### Implementation

- Added model-independent DetectionReference structures and strict JSON parsing with approved/exhaustive flags, unique class/frame keys, bounds, version and source identity.
- Implemented continuous-coordinate IoU, deterministic descending-confidence class/frame-specific greedy one-to-one matching, micro operating counts and per-class/per-frame metrics. Undefined zero-denominator metrics remain null.
- Implemented the documented UBAAS 101-point AP protocol, macro mAP for IoUs 0.50 to 0.95 and explicit configurable thresholds. AP operates on available stored predictions, not recreated raw scores. Not an official COCO evaluator.
- Added read-only repeatable-read PostgreSQL snapshot of a completed run; matching source/video IDs and all approved reference frames are required, unreviewed frames excluded and counted.
- Added JSON reporting CLI with no overwrite, provenance and deterministic reference/prediction hashes, known-answer sample and documentation.
- No schema, migration, Docker or requirements changes.

### Actual verification

- User-reported Windows regression for 6.3.4: 444 passed in 55.15 s.
- Temporary PostgreSQL 16.2 UTF-8 database, existing migrations applied, Alembic check no new upgrade operations.
- New detection-evaluation suite: **76 passed in 2.22 s**; complete suite: **520 passed in 16.56 s** with prior real YOLO11n CPU checkpoint/sample opt-in.
- Known-answer synthetic demonstration yielded TP=1, FP=2, FN=1, precision=1/3, recall=1/2, F1=0.4, AP/mAP=51/101. These are invented demonstration inputs, not accuracy on real YOLO or research footage.
- Verified class/frame specificity, matching and AP numerics, reference validation, read-only service, coverage, provenance, CLI success/failure/no-overwrite and deterministic reporting. No real research ground truth was supplied. Official benchmark parity, large-scale performance and Windows acceptance remain unverified.

### Acceptance / next

Run Alembic current/check, evaluation and full test suites. See docs/DETECTION_EVALUATION.md. Phase 6 engineering is implemented; actual independent scientific validation still required. Next: **7.1 Tracking Data Models**.

## Phase 7.1 — Tracking Data Models (2026-12-21)

### Implementation

- Designed and implemented TrackingInput, TrackObservation and TrackingResult in src/tracking, using existing DetectionResult, FrameInput and BoundingBox types.
- Added source/evidence, proposed visibility and lifecycle enums; detection-associated observations retain original detector ordinal, class and confidence, predicted/unobserved tracks explicitly lack current detector evidence. Optional independent tracking confidence is not fabricated.
- Added exact source metadata validation, original-coordinate bounds, one observation per tracker ID per frame, one current detection per track association, deterministic ordering, geometry/count/lookup properties and empty-frame support.
- Algorithm tracker IDs are scoped by an opaque tracking session token, never UBAAS Track or Subject IDs. No database changes, lifecycle transitions, backend integration or identity assignment.
- Updated the detection/tracking architectural contract and new tracking model documentation without removing previous README content.

### Actual verification

- User-reported Windows regression at 6.3.5: 520 passed in 61.25 s.
- New offline tracking tests: **115 passed in 0.33 s**; full review suite: **635 passed in 9.76 s** using isolated PostgreSQL 16.2 and previous genuine YOLO11n CPU opt-in.
- Existing migrations applied; Alembic check reported no new upgrade operations. No package or schema changes.
- No actual tracking algorithm or ground-truth tracking evaluation is present yet. Windows phase acceptance, tracker behavior, multi-frame accuracy, GPU and long-video performance remain unverified.

### Acceptance / next

Run tracking model and complete regression tests. See docs/TRACKING_MODELS.md. Next: **7.2 Tracker Interface and Exceptions**.

## Phase 7.2 — Tracker Interface and Exceptions (2026-12-21)

### Implementation

- Implemented TrackerInterface abstract backend hooks and common guarded update/reset/close methods; normalized raw or wrapped detector input and optional matching image requirement.
- Validated returned domain result and tracker/session identity, exact input frame metadata and original detection evidence. Forwarded true empty detector frames.
- Added UUID session namespace generation and rotation on successful reset. Failed/interrupted backend update or invalid result blocks further updates until successful reset; input preflight errors do not poison a session.
- Added typed error hierarchy, cause preservation, terminal close and context-manager cleanup that retains primary failures.
- Existing domain models, database, video pipeline and requirements unchanged. No concrete tracker or sequence-level orchestration yet.

### Actual verification

- User-reported Windows full suite for 7.1: 635 passed in 49.44 s.
- New offline interface/exception tests: **92 passed in 0.49 s**. Complete review suite: **727 passed in 14.48 s** on disposable PostgreSQL 16.2 UTF-8 with previous real YOLO11n CPU opt-in.
- Existing migrations applied; Alembic check reported no new upgrade operations.
- Verified abstract hooks, capabilities and image validation, empty-frame forwarding, input/output evidence/session checks, exceptions, failure/reset recovery, interruption and context close behavior using fake adapters.
- Real tracker algorithms, chronological sequence enforcement, performance, actual resource release on GPU and phase Windows acceptance remain unverified.

### Acceptance / next

Run interface/exception tests and full regression. See docs/TRACKER_INTERFACE.md. Next: **7.3 Tracking Service**.

## Phase 7.3 — Tracking Service (2026-12-21)

### Implementation

- Implemented TrackingService as synchronous, model-independent orchestration, accepting DetectionResult/TrackingInput or running the existing DetectionService on original FrameInput.
- Added cross-frame preflight: default contiguous index sequence, explicit fixed stride, strictly increasing original timestamps, stable frame dimensions and detection model name; true empty results are forwarded.
- Added exclusive tracker adoption after successful reset, optional borrowed detector, immutable successful-prefix progress counters, lazy iterator with session/interleaving checks, and terminal cleanup.
- Failed stateful backend update or invalid output blocks subsequent updates until reset. Detector/input/sequence errors prior to tracker advancement retain the successful prefix.
- Source/video identity and checkpoint consistency beyond model name remain caller responsibilities. No decoder loop, actual MOT adapter, track persistence, identity approval or GUI work in this phase.

### Actual verification

- User-reported Windows full suite for 7.2: **727 passed in 58.77 s**.
- New offline suite: **86 passed in 0.52 s**. With the opt-in genuine YOLO11n CPU connection test: **87 passed in 8.05 s**.
- Final review regression: **814 passed, 1 warning in 28.70 s**, using a disposable UTF-8 PostgreSQL 16.2 database and previous YOLO weights/sample settings. The warning originates from the installed anyio pytest plugin using a deprecated pytest alias.
- Existing migrations applied; Alembic check reported no new upgrade operations. No package or schema change.
- With no real-model opt-in, the five genuine-model tests (four existing and one new) are expected to skip; 809 offline/full non-opt-in tests remain.
- Phase 7.3 Windows acceptance, real multi-object tracking accuracy, GPU and long-video performance remain unverified.

### Acceptance / next

Run the tracking service suite and full regression. See docs/TRACKING_SERVICE.md. Next: **7.4 ByteTrack Integration**.

## Phase 7.4 — ByteTrack Integration (2026-12-21)

### Implementation

- Added immutable validated ByteTrackConfig and ByteTrackTracker backed by the genuine Ultralytics BYTETracker instance. Consumes existing standardized detections/optional original-frame wrapper without re-running YOLO or requiring tracker weights.
- Configured one detector class per execution, default COCO person (0). Filtered candidate ordinals are preserved through both confidence subsets and mapped to exact original detection evidence; confirmed track boxes clipped to original frame bounds, invalid rows fail closed.
- Implemented per-instance ID allocation across old/global and new/local-counter backend APIs, independent resets and correct empty-frame forwarding. Backend computes its own association/motion/internal aging. Explicit lost/removed/predicted domain observations remain planned for Phase 7.6.
- Updated single requirements.txt with lap>=0.5.12,<1 and packaging>=23 for dependency version validation, maintaining all prior requirements.
- Documented detector confidence threshold alignment, original timestamps, fixed stride vs. sampled motion units, caller-owned detector, model provenance and limitations.

### Actual verification

- User-reported previous Windows suite: 814 passed in 24.69 s.
- New test suites with actual YOLO11n CPU opt-in and actual ByteTrack: **103 passed in 8.16 s**, Ultralytics 8.4.251, lap 0.5.14, NumPy 2.3.5.
- Isolated version compatibility runs with Ultralytics 8.3.0: 102 passed, 1 skipped in 4.50 s; Ultralytics 8.3.200: 102 passed, 1 skipped in 3.33 s. Used NumPy 1.26.4/OpenCV 4.11.0 for those older installs; actual MOT synthetic sequence tests ran, only the opt-in YOLO test skipped.
- Final review regression: **917 passed, 1 warning in 34.03 s** with UTF-8 PostgreSQL 16.2, real-model opt-in enabled, and Ultralytics 8.4.251. The warning originates in the environment's anyio pytest plugin.
- Existing migrations applied; Alembic check reported no new upgrade operations. With weights opt-in unset, six genuine YOLO tests across the project are expected to skip (911 non-opt-in tests).
- No scientific benchmark accuracy, long natural-video tracking performance, Windows stage acceptance, GPU performance or every possible Ultralytics version certified. The real-model test uses repeated frames; synthetic moving detections verify MOT contract behavior but are not a research dataset.

### Acceptance / next

Install requirements, run the two ByteTrack suites, and run all tests. See docs/BYTETRACK.md. Next: **7.5 BoT-SORT Integration**.

## Phase 7.5 — BoT-SORT Integration (2026-12-21)

### Implementation

- Implemented genuine Ultralytics BOTSORT adapter and validated immutable BoTSortConfig with default sparseOptFlow and explicit none GMC. Appearance Re-ID is disabled and enabling it is rejected until the separate Phase 9 implementation.
- Added create_tracker for canonical independent ByteTrack or BoT-SORT sessions. Extracted shared compatibility helpers for backend versions, per-instance IDs, exact original detector ordinals through confidence subsets and class filtering, protected geometry and evidence validation; previous ByteTrack tests remain unchanged.
- Enforced matching source pixels on actual GMC frames, including empty detections. Accepted uint8 BGR, grayscale, one-channel and BGRA through private contiguous BGR working buffers; none mode never forwards unused pixels. Reset clears backend/GMC history.
- Confirmed actual sparse optical-flow translation of a deterministic textured frame and consistent algorithm ID over the translated detections. Synthetic translation validates this case, not broad real-world camera-motion robustness.
- Preserved the new research alignment section in README, including the MOHAWk profile, independent validation and environmental-intervention goals. No premature MOHAWk coding assumptions or identity scope expansion introduced.

### Actual verification

- User-reported Windows Phase 7.4: **917 passed in 30.68 s**.
- New suites with real YOLO11n CPU and real BoT-SORT opt-in: **98 passed in 9.44 s** (97 no checkpoint required plus one opt-in); Ultralytics 8.4.251, lap 0.5.14.
- Combined ByteTrack and BoT-SORT suites on isolated older backends: Ultralytics 8.3.0, **199 passed, 2 skipped in 4.71 s**; Ultralytics 8.3.200, **199 passed, 2 skipped in 3.33 s**. Only two actual-YOLO opt-in tests skipped; actual synthetic MOT/GMC tests ran.
- Final review regression: **1015 passed, 1 warning in 41.64 s** with UTF-8 PostgreSQL 16.2, existing migrations and genuine YOLO CPU opt-in. The warning originates in the installed anyio pytest plugin.
- Alembic check reported no new upgrade operations. No package, model asset or schema changes.
- Without real YOLO checkpoint opt-in, seven tests across the project are expected to skip (1008 non-opt-in tests remain).
- Windows acceptance for this phase, other GMC algorithms, appearance Re-ID, MOT benchmark accuracy, long natural-video performance, subject identity review, explicit lifecycle output and behaviour-level validity remain pending.

### Acceptance / next

Run the two BoT-SORT suites and all existing tests. See docs/BOTSORT.md. Next: **7.6 Track Lifecycle and Empty-Frame Handling**.


## Phase 7.6 — Track Lifecycle and Empty-Frame Handling

Previous user-verified regression: 1015 passed in 60.04 s.

Implemented optional lifecycle projection for ByteTrack and
BoT-SORT with explicit unobserved evidence semantics, terminal
removal, reactivation and session reset isolation.

Run tests/test_track_lifecycle.py and the full test suite before
recording this phase as verified.

Next: Phase 7.7 — Tracking Persistence and Integration Tests.


## Phase 7.7 — Tracking Persistence and Integration Tests (2026-12-21)

Phase 7.6 user confirmation: 57 lifecycle tests passed in 28.46 s;
full Windows suite 1072 passed in 44.56 s. Git branch clean after commits
edc2422 and f9e2056.

Implemented raw tracking runs, frames, proposals and observations,
with completed-source detection evidence links, exact original frame
metadata, explicit lifecycle history, session isolation and backend
configuration/version provenance. Existing Track/Subject tables remain
unchanged. Repository writes use run locks and savepoints; service
owns short transactions and supports bounded batches and replay of
completed detector runs. Failed/cancelled executions preserve committed
prefixes. No automatic retry or state resume is offered.

Migration 77c0a1e00001 follows 30b6c3d00101. Verified upgrade/downgrade/
re-upgrade only on disposable PostgreSQL with a pre-existing detection
sentinel, plus clean Alembic schema check. Deferred raw evidence foreign
keys protect individual referenced records at commit while allowing
whole-source/project cascade deletion.

75 new tests cover evidence, state and session validation, transactional
rollback, concurrent writers, real ByteTrack and BoT-SORT (GMC and fixed
camera), run completion/failure/cancellation and PostgreSQL constraints.
Full review suite with supplied YOLO11n checkpoint and sample: 1147
passed, 1 external anyio pytest plug-in warning in 29.48 s.

No dependency or model changes. Run upgrade head before executing
the new tests on the configured development/test database.
See docs/TRACKING_PERSISTENCE.md and docs/verification/PHASE_7_7.md.

Next: Phase 8 — Tracking Evaluation and Optimisation.


## Phase 8.1 — Reference Tracking Datasets (2026-12-21)

User confirmed phase 7.7 on Windows: 75 dedicated tests passed in 48.91 s;
1147 full tests passed in 89.19 s after running current, upgrade head
and check. Initial tracking_runs UndefinedTable was resolved by applying
the existing revision 77c0a1e00001, without source changes.

Implemented immutable versioned sequence reference data, identity and
frame coverage validation, dataset manifests and exact source overlap
checks, canonical hashes, strict curated MOT ground truth conversion,
read-only persisted-run alignment and a CLI. Research reference IDs
are not algorithm or Subject IDs. Missing reference/prediction frames
cannot silently count as empty. MOT ignore/distractor rows are rejected;
full official benchmark preprocessing and metric calculation are later
work. No external dataset is distributed; the example is synthetic.

118 added tests. Full review regression with real YOLO checkpoint
and PostgreSQL 16.2: 1265 passed, 1 external pytest-plugin warning in
132.11 s. Native synthetic example validated through CLI. Alembic check
clean. No requirement or migration changes. User-Windows acceptance
pending; large dataset performance, independent annotation quality,
metric correctness and research validity remain future verification.

See docs/TRACKING_REFERENCE_DATASETS.md and docs/verification/PHASE_8_1.md.
Next: Phase 8.2 — IDF1 and HOTA Evaluation.


## Phase 8.2 — IDF1 and HOTA Evaluation (2026-12-21)

Phase 8.1 Windows acceptance received: 118 dedicated tests passed in
71.59 s, full regression 1265 passed in 125.51 s; the synthetic dataset
validation returned the expected hash and sequence coverage.

Implemented model-independent, class-separated IDF1 and HOTA metrics
with strict frame alignment, global trajectory identity assignment,
association-weighted frame matching and all 19 localization thresholds.
Explicit inclusion policy defaults to confirmed detector-associated
observations; excluded outputs are counted. Added read-only evaluation
service, provenance-rich JSON CLI and an analytical synthetic example.
No source, annotation or research identity mutations. Added SciPy to
the unified dependency file. No database or model asset changes.

Dedicated regression: 83 passed, 1 external warning in 3.37 s.
Full regression: 1348 passed, 1 external warning in 13.83 s.
Alembic check clean. Independent TrackEval 1.3.0 differential check:
300 deterministic synthetic scenes, 70,200 scalar comparisons,
maximum absolute difference 2.22e-16 (tolerance 1e-12).
See docs/TRACKING_EVALUATION.md and docs/verification/PHASE_8_2.md.
The result verifies mathematical implementation, not empirical accuracy.
Windows acceptance of phase 8.2 remains pending.

Next: Phase 8.3 — ID Switch and Fragmentation Analysis.


## Phase 8.3 — ID Switch and Fragmentation Analysis (2026-12-21)

Phase 8.2 Windows acceptance: 83 dedicated tests passed in 43.91 s,
1348 full tests passed in 114.78 s.

Added a CLEAR-style UBAAS continuity protocol reusing the strict
Phase 8.2 selection and alignment logic. Implemented priority for
valid previous-sample matches, global last-match ID switch events,
present-reference recovered fragmentation, separate absence-only recovery,
per-reference coverage and gap statistics, frame-level match/FP/FN
audit evidence and pooled statistics. Added read-only stored-run
analysis and exclusive JSON export CLI. No physical occlusion inferred,
no automatic correction or identity linkage.

Focused run: 84 passed, 1 external warning in 3.24 s. Full run:
1432 passed, 1 external warning in 15.97 s. Alembic check clean.
TrackEval CLEAR 1.3.0 restricted comparison: 300 synthetic scenes,
1,800 scalar comparisons, maximum difference 2.22e-16. Phase 8.2
numerical comparison repeated successfully; previous demo byte-identical.
The UBAAS absence and empty-frame rules intentionally differ from
the reference tool in cases outside the restricted comparison subset.
No dependency or schema changes. Windows acceptance pending.

See docs/TRACKING_CONTINUITY.md and docs/verification/PHASE_8_3.md.
Next: Phase 8.4 — Occlusion and Lost-Track Scenarios.


### Phase 8.4 — Visibility and Lost-Track Diagnostics

- Phase 8.3 Windows acceptance: 1432 tests passed.
- Added reference visibility strata, contiguous occlusion and missed-reference episodes, immediate recovery and identity preservation diagnostics, read-only service and CLI.
- Added 11 passing focused synthetic tests; full regression pending. No dependency or schema changes.
- See [Tracking Occlusion](docs/TRACKING_OCCLUSION.md) and [verification](docs/verification/PHASE_8_4.md).


## Phase 8.4 Part 2 — Recovery window and conditional identity diagnostics

Adds configurable delayed recovery, censoring, timestamp-based mean recovery delay and conditional visibility identity scores (not official IDF1). See docs/TRACKING_OCCLUSION.md. Baseline: 1443 tests confirmed on Windows. Local targeted regression: 168 passed. Two PostgreSQL integration tests added but not executed locally; full-suite verification pending.

Phase 8.5 (initial): bounded grid search over saved detections, fixed-camera ByteTrack and BoT-SORT (GMC disabled), sequence-macro HOTA then IDF1 ranking. Development/validation only; test split rejected. No real-data winner established. Database replay integration and full regression remain to be verified. No new dependency or migration.


## Phase 8.5 Part 2 — Verified Tracker Comparison and Parameter Optimisation (2026-12-21)

- Phase 8.5 initial Windows acceptance: 8 focused tests passed in 15.40 s; **1461 full tests passed in 96.96 s**.
- Added completed-source/hash/frame/taxonomy preflight and per-candidate detection digest verification; identical saved results replayed through independent ByteTrack and BoT-SORT configurations.
- Added optional BoT-SORT sparseOptFlow GMC using verified original video pixels and nominal-FPS frame alignment; fixed-camera mode remains the default. No appearance Re-ID or automatic identity decisions.
- Added schema-2 experiment reports, reproducible parameter grids, macro HOTA/IDF1 ranking, continuity/ID switch/fragmentation diagnostics, visibility strata and delayed recovery statistics. Optional held-out test manifests check exact source overlap without tuning on test data.
- Added **20 tests**; PostgreSQL/actual-tracker focused review: **28 passed in 5.10 s**, complete local review: **1481 passed in 20.01 s** (one external pytest-plugin deprecation warning in each). Alembic check clean.
- No new dependencies, migration, models or datasets. Controlled fixtures verify software correctness, not empirical tracker superiority; independent reviewed test data, site/person/split separation and Windows acceptance remain necessary. GMC is limited to matching nominal-FPS original video evidence.
- See [Tracker Comparison](docs/TRACKER_COMPARISON.md), [example plan](docs/examples/tracker_comparison_plan.example.json) and [verification](docs/verification/PHASE_8_5.md).
- Next: **8.6 — Performance Regression Tests**.


### Phase 8.6 (initial)
19 unit tests passed; 52 selected tests passed. Database smoke test pending DATABASE_URL configuration. See verification/PHASE_8_6.md.


## Phase 8.6 Part 2 — Profiled Performance Regression and Long-sequence Optimisation (2026-12-21)

- Phase 8.6 initial Windows acceptance supplied by researcher: 20 focused tests passed in 63.13 s and **1501 full tests passed in 108.31 s**.
- Added opt-in per-update timing at the tracking persistence boundary, schema-2 profiler reports by candidate/reference/repetition, tracker-only effective FPS, mean/median/P95/P99/max and early/late latency. DB/image decoding and callback time are excluded from frame latency; full experiment duration remains separate.
- Added sampled process RSS and optional per-device PyTorch CUDA allocator peaks, environment/thread fingerprints and matching-profile regression checks. CPU-only/no CUDA is explicitly unavailable, not zero. Peak RSS is sampled, not an exact OS lifetime peak; CUDA allocator metrics are not total VRAM. Schema-1 benchmark remains available via --legacy.
- Added exact positive-edge component identity assignment and a sparse global HOTA alignment path, preserving the full sequence and original metric protocol. Dense path remains for small problems; per-frame, component and sparse-pair resource guards remain. Conditional visibility identity statistics use the same exact component assignment.
- Added **30 tests**; full isolated PostgreSQL/actual-tracker review: **1531 passed in 22.20 s**, focused performance review: **50 passed in 5.30 s** (one external pytest-plugin deprecation warning each). Alembic check clean. The 3,200-identity synthetic long sequence (10.24M hypothetical global cells) completes with perfect expected IDF1/HOTA; dense/sparse parity and component-vs-dense assignment tests pass.
- Added psutil to the single requirements.txt as a direct dependency. No schema/migration or model assets added. Actual CUDA hardware, independent urban benchmark performance and very dense/large sequence limits are not established by these fixtures. See [Tracking Performance](docs/TRACKING_PERFORMANCE.md) and [verification](docs/verification/PHASE_8_6.md).
- Phase 8 software acceptance awaits the researcher's Windows regression. Next: **9.1 — Re-ID Interface**; identity proposals remain researcher-reviewed, never automatically approved.


## Phase 9.1 — Person Re-Identification Interface (2026-12-21)

- Researcher Windows acceptance of Phase 8.6: 50 focused and 1531 full tests passed.
- Added `src/reid` model-independent appearance extraction contract, observation provenance, BGR crop validation, immutable L2-normalized embeddings and same-model cosine similarity.
- No automatic identity linking, model weights, database writes, or new dependencies. Model fingerprint is supplied by the adapter; actual weight verification is deferred.
- 31 focused mock-backed tests passed locally; full-suite and real-model validation remain pending. See `docs/REID_INTERFACE.md`.


## Phase 9.2 — OSNet Integration (initial)

- Researcher confirmed 1562 tests at Phase 9.1. Added a trusted TorchScript OSNet embedding adapter with SHA-256 verification, explicit CPU/CUDA selection, RGB preprocessing and validated output.
- 41 focused tests passed (10 new); synthetic model only. Actual pretrained OSNet, CUDA hardware and full-suite validation remain outstanding. No dependencies or schema changes. See `docs/REID_OSNET.md` and `docs/verification/PHASE_9_2.md`.


## Phase 9.2 — ExportedProgram revision

- Supersedes the initial TorchScript adapter above with `torch.export.export`, `torch.export.save`, `torch.export.load` and `ExportedProgram.module()` using `.pt2` artifacts.
- Fixed input contract, trusted digest verification and explicit device selection retained; export for the target device. No automatic identity links.
- Local CPU PyTorch 2.10.0: 44 focused tests passed, one deserialization warning. Real OSNet, CUDA, PyTorch 2.16 and full suite remain unverified. Expected full total: 1575. See `docs/REID_OSNET.md`.


## Phase 9.2 Part 2 — Pretrained OSNet export and validation

- Researcher confirmed the revised adapter on Windows with PyTorch 2.16.0+cpu: 44 focused and 1575 total tests passed.
- Added the attributed native OSNet x1.0 architecture, SHA-256-gated checkpoint loading, strict feature-tensor validation, a local checkpoint-to-PT2 export CLI and a reproducible parity manifest. Only the optional training classifier is excluded. All 565 feature tensors loaded from the upstream MSMT17 checkpoint.
- Export validation checks eager and reloaded outputs on three controlled probes and the production 512-dimensional normalized embedding contract. No model weights are bundled; no automatic downloads or identity linking, database migrations or new dependencies.
- See `docs/REID_OSNET.md`, `docs/verification/PHASE_9_2.md` and `docs/verification/phase_9_2_osnet_export.json`. Recognition accuracy and CUDA remain to be evaluated. Next: Phase 9.3 — Appearance Feature Extraction.
- PyTorch 2.16 rejects the older official checkpoint container in safe-loading mode. A separate one-time tensor-only repack produces the modern ZIP-format checkpoint without changing the main environment. The original source hash is preserved in provenance.
- Final local Linux CPU verification using PyTorch 2.16.0+cpu and torchvision 0.29.2+cpu: 64 focused and 1595 full-suite tests passed (20 additional tests); one unrelated AnyIO deprecation warning. All 567 tensors survived repacking exactly, and all three export parity probes had zero maximum absolute error. Alembic check clean. Windows verification of this part remains pending.


## Phase 9.3 — Frame Appearance Feature Extraction

Added frame-local detection-associated appearance extraction with original detector crops, configurable quality filters, skip diagnostics and provenance validation. No automatic identity assignment. See `docs/REID_APPEARANCE_EXTRACTION.md` and `docs/verification/PHASE_9_3.md`.


## Phase 9.4 — Track Appearance Gallery

Added bounded in-memory appearance galleries scoped by video, tracking session and tracker ID, with single-model validation, atomic batch insertion, duplicate handling and explicit removal. Defaults: 20 samples per track, 10000 tracks. No identity assignment or persistence. See `docs/REID_APPEARANCE_GALLERY.md` and `docs/verification/PHASE_9_4.md`.


## Phase 9.5 — Similarity Matching

- Read-only pairwise cosine comparison of retained appearance samples within one video and tracker session. Distinct track keys required; missing evidence rejected.
- Mean (default), maximum and top-k mean aggregation; k is capped at available pair count. Scores range from -1 to 1 and are not calibrated identity probabilities. No automatic linking, candidate ranking or subject mutation.
- Gallery model compatibility is inherited from the single-model gallery. Pairwise matrix uses O(n*m) memory; default gallery capacity is 20 samples per track. No new dependencies or migration.
- Verification: 17 new tests; matching plus gallery: 36 passed; all Re-ID: 119 passed, 1 skipped (optional real checkpoint), 1 PyTorch warning. Full Windows suite pending; expected 1651 passes with previous optional test enabled. No real-world accuracy claim.


## Phase 9.6 — Local trajectory continuity proposals (Part 1)

Adds immutable endpoint evidence and pending-only proposals for distinct tracks within one video and tracking session. Requires strictly increasing frame and time, caller-supplied positive time and pixel-distance limits, and actual first/last observations in a shared fixed-camera coordinate system. No appearance matching, identity assignment, automatic merging, persistence or review workflow. Thresholds require local calibration. This is a pairwise primitive, not a batch candidate generator.

Verification: 14 dedicated synthetic tests passed in the Linux environment. Full Windows regression remains pending. No dependency or schema changes.


## Phase 9.6 Part 2 — Batch local continuity candidate generation

- User-confirmed Part 1 on Windows: 1665 total, 50 shared and 14 dedicated tests passed.
- Added immutable first/last detector-associated track spans and collection from chronological TrackingResult objects, explicit candidate policy, scoped temporal-window generation, duplicate/conflict controls, deterministic IDs and review ranking by time gap then pixel distance. The batch records checked/rejected/eligible/omitted counts; input/pair budgets fail closed and the output cap reports truncation.
- All proposals remain pending, in-memory, within a single fixed-camera video/session slice. No appearance comparison, automatic identity linking, persistence, GUI or subject mutations. Thresholds must be calibrated; ranks are review order, not identity probabilities.
- Verification on Linux CPU PyTorch 2.16.0+cpu: 37 new tests passed, 87 shared tests passed, 170 Re-ID tests passed and one skipped, full suite 1701 passed and one optional pretrained OSNet test skipped. One unrelated AnyIO deprecation warning. Alembic check clean. Expected user full total with previous optional tests enabled: 1702.
- No new dependencies, schema changes or model changes. See `docs/REID_CANDIDATES.md`, `docs/verification/PHASE_9_6.md` and `docs/verification/phase_9_6_batch_candidates.json`. Next: 9.7 — Human-in-the-Loop Re-ID Review.


## Phase 9.7 — Human-in-the-Loop Re-ID Review

- User confirmed Phase 9.6 Part 2 on Windows: 1702 total, 87 combined and 37 dedicated tests passed.
- Added a bounded single-worker candidate review queue with explicit approve, reject, uncertain, defer and reopen actions, validated immutable candidate evidence, status filtering and summaries. Each decision requires a reviewer ID, reason, UTC timestamp and expected revision; corrections require a separately logged reopening. Incompatible simultaneous approvals of alternative successors/predecessors are rejected without automatically resolving other proposals.
- Immutable append-only in-memory audit events preserve the candidate ID, reviewer, timestamp, action, previous/new status, sequence, revision and reason. Approval refers to a local continuity proposal only, never identity assignment or a track/subject merge. No automatic appearance matching, authentication, database changes or GUI. Durable review storage and multi-worker transactions remain future work.
- Linux CPU PyTorch 2.16.0+cpu verification: 51 new tests passed, 102 shared tests passed, 221 Re-ID tests passed with one optional pretrained OSNet test skipped, full suite 1752 passed with that one skip. One unrelated AnyIO deprecation warning; Alembic check clean. Expected Windows full count with the previous optional tests enabled: 1753.
- All previous requirements and model artifacts are unchanged. See `docs/REID_REVIEW.md`, `docs/verification/PHASE_9_7.md` and `docs/verification/phase_9_7_review_example.json`. Next: Phase 9.8 — Re-ID Persistence.


## Phase 9.8 — Re-ID Persistence (local continuity review)

- User confirmed Phase 9.7 on Windows: 1753 total, 102 combined and 51 dedicated tests passed.
- Added normalized PostgreSQL review batch, candidate and event tables. Additive Alembic revision 98c0a1e00001 follows 77c0a1e00001; no existing table changes. A completed tracking/detection run and explicit complete fixed-camera frame slice are required. Candidate evidence is generated from stored detection-associated person track boxes using Phase 9.6.
- Introduced transactional ReIDPersistenceService for idempotent batch creation, listing, immutable snapshot recovery and explicit reviewer decisions. Batch/source row locks serialize service writes, scoped foreign keys and unique/check constraints preserve relational integrity, and replay through Phase 9.7 validates revision/status history and competing approvals. Candidate fingerprint checks retained evidence and deduplication; no automatic linking or subject/track mutations.
- Review history is durable and append-only via the service. Source deletion cascades according to existing project lifecycle. Privileged SQL changes are not cryptographically tamper-evident; reviewer authentication, cross-batch reconciliation, appearance embedding storage and GUI remain separate future work.
- Local Linux CPU PyTorch 2.16.0+cpu: 43 new tests passed; 145 related tests passed; full suite 1795 passed, 1 optional pretrained OSNet test skipped, 1 unrelated AnyIO warning. Expected Windows total with previous optional tests enabled: 1796. Upgrade/downgrade/re-upgrade, prior synthetic project/video preservation and Alembic check verified on isolated PostgreSQL.
- No requirements or model changes. See `docs/REID_PERSISTENCE.md`, `docs/verification/PHASE_9_8.md` and `docs/verification/phase_9_8_persistence_report.json`. Next: Phase 9.9 — Re-ID Evaluation.


## Phase 9.9.1 — Evaluation Architecture

Added immutable scoped reference pairs and read-only confusion counts for retained local continuity proposals. Uncertain and unlabelled predictions remain separate. Eight dedicated tests passed locally; full regression pending. No dependency or migration changes. See docs/REID_EVALUATION.md and docs/verification/PHASE_9_9_1.md.


## Phase 9.9.2 — Reference Dataset and Ground Truth

Phase 9.9.2 adds strict schema-version-1 JSON loading for local track continuity references. Each file has a reference ID, video ID, tracking session ID, annotation source, version and ordered labelled pairs. Labels are positive, negative or uncertain; unlabelled pairs are omitted. Duplicate JSON keys, duplicate directed pairs, invalid IDs and unknown fields are rejected. SHA-256 fingerprints original bytes, not annotation authenticity. Input is limited to 16 MiB. The example is synthetic. Annotation independence and track existence require researcher verification. No database or dependency changes.


## Phase 9.9.3 — Evaluation Metrics

Phase 9.9.3 adds descriptive metrics for retained local continuity proposals: precision, recall, F1, specificity, accuracy, negative predictive value and definite-label prediction coverage. Undefined ratios return None (JSON null); uncertain and unlabelled predictions are excluded from confusion-based metrics. Accuracy and specificity apply only to explicitly labelled pairs. Recall measures the retained queue, not uncapped generation. F1 uses 2TP/(2TP+FP+FN). No identity linking, dependency or database changes. Ranking, threshold analysis and real-data validation remain future work. 39 dedicated tests and 167 related tests passed locally; full regression pending. Expected Windows total: 1861.


## Phase 9.9.4 — Candidate Ranking Evaluation (2026-12-22)

- Researcher confirmed Phase 9.9.3 on Windows: 39 dedicated, 65 evaluation-related, 167 combined and 1861 full-suite tests passed.
- Added read-only, versioned Top-K evaluation of the original retained global local-continuity review queue. Configurable cutoffs, judged precision, recall of known positive pairs, definite-label coverage, precision lower/upper bounds, first known positive rank, and explicit retained/eligible/omitted counts. Unknowns occupy their original ranks, and zero-denominator ratios return None (JSON null).
- Prefix size is min(k, retained_count); no padding or inferred negatives. Empty batches require caller-supplied original source scope. Scope, evidence, canonical IDs, ordering and counts are validated using the existing candidate review validator. No identity assignment, automatic merges, model or schema changes. No real-data performance claim or per-query identity retrieval mAP/CMC.
- Local Linux Python 3.12.16 / PyTorch 2.16.0+cpu: 51 dedicated, 116 evaluation-related and 218 combined tests passed; full regression 1911 passed and 1 optional pretrained OSNet test skipped (one unrelated AnyIO deprecation warning). Alembic check clean on isolated PostgreSQL. Expected researcher Windows total with the previous optional test enabled: 1912. See docs/REID_RANKING_EVALUATION.md, docs/verification/PHASE_9_9_4.md and the synthetic ranking example JSON.
- Requirements and migrations unchanged. Next planned subphase: 9.9.5 — Threshold and Policy Evaluation.


## Phase 9.9.5 — Threshold and Policy Evaluation (2026-12-22)

- Researcher confirmed Phase 9.9.4 on Windows: 51 dedicated, 116 evaluation-related, 218 combined and 1912 full-suite tests passed.
- Added a bounded, deterministic, read-only Cartesian grid of local temporal-gap (seconds) and endpoint-distance (pixels) gates. Each policy regenerates the queue on identical fixed spans and common input/pair/output budgets. Per-video counts, metrics and original-rank summaries; pooled confusion metrics; defined-case macro precision, recall, F1 and coverage; conservative precision bounds and workload (eligible, retained, omitted and scan counts). No implied negatives from unknown labels.
- Only declared development/validation cases, one source session per video and one split per report. All referenced tracks must occur in the supplied spans. Report includes reference version/source/SHA-256, independent source scope, ordered-span fingerprint, explicit policies and global budget. Budget failures return no partial report. The caller must establish label independence, split integrity and source completeness; metadata cannot authenticate those assertions.
- Optional researcher-specified minimum pooled recall, precision lower bound and label coverage select the feasible trial with minimum retained workload (deterministic ties); undefined metrics never qualify. No automatic application or identity linking, no universal thresholds, no real-data accuracy claim, no OSNet similarity calibration.
- Linux Python 3.12.16 / PyTorch 2.16.0+cpu: 80 dedicated, 196 evaluation-related and 298 combined tests passed. Entire suite: 1991 passed, 1 optional real pretrained OSNet test skipped, 1 unrelated AnyIO deprecation warning (257.15 seconds). Alembic upgrade and check successful on isolated PostgreSQL. Expected Windows total with the previously enabled optional test: 1992, pending researcher confirmation. See docs/REID_POLICY_EVALUATION.md, docs/verification/PHASE_9_9_5.md and the generated synthetic policy example JSON.
- Requirements, existing model artifacts and migrations unchanged. Next planned subphase: 9.9.6 — Error Analysis and Failure Cases.


## Phase 9.9.6 — Error Analysis and Failure Cases (2026-12-22)

- Researcher confirmed Phase 9.9.5 on Windows: 80 dedicated, 196 evaluation-related, 298 combined and 1992 full-suite tests passed.
- Added read-only, bounded diagnosis of the union of retained local continuity proposals and explicit directed reference pairs, with all known/unknown outcomes, original retained IDs/ranks, source endpoint presence and measurements, and retained alternative-successor/predecessor counts. No inferred negative pairs or causal identity claims.
- The original source span tuple, independently supplied video/session scope and policy must reproduce the validated candidate batch exactly before attribution. False negatives have one primary operational reason: missing both/previous/following spans, non-positive time gap, gap threshold, non-increasing frame, distance threshold, or output cap. Numeric distance overflow is explicit and JSON-safe; unknown labels do not count as errors. Missing spans are reported, not assumed to be detection failures.
- Immutable diagnostics and reason counts are bounded by a 100,000-row limit; budget or replay failures return no partial report. Scope, original policy, queue counters, ordered-span SHA-256 and semantic reference digest support reproducibility, not source authentication. No changes to tracks, identity decisions, models, database or migrations.
- Linux Python 3.12.16 / PyTorch 2.16.0+cpu: 56 dedicated, 252 evaluation-related and 354 combined tests passed; whole suite 2047 passed, 1 optional real pretrained OSNet test skipped, 1 unrelated AnyIO deprecation warning (43.62 seconds). Alembic upgrade/check successful on isolated PostgreSQL. Expected Windows total with the previously enabled optional test: 2048. See docs/REID_ERROR_ANALYSIS.md, docs/verification/PHASE_9_9_6.md and generated synthetic example covering every miss category.
- Requirements and all previous model artifacts unchanged. Next planned subphase: 9.9.7 — Evaluation Reporting and Export.


## Phase 9.9.7 — Evaluation Reporting and Export (2026-12-22)

- Researcher verified Phase 9.9.6 on Windows: 56 dedicated, 252 evaluation-related and 354 combined tests passed; full suite 2040 passed, 8 skipped, 0 failed (2048 collected). The reasons for the eight Windows skips were not supplied; use pytest -q -rs to display them.
- Added immutable, versioned single-case research reports combining consistent replay/error, confusion metrics, original-rank prefixes and optional same-source development/validation policy comparisons. Explicit experiment ID, split, source scope, reference version/source/file SHA-256 and semantic fingerprints retained. Fixed-policy test reporting is supported; grid comparison on declared test data is rejected. Standalone multi-video policy reports can also be exported.
- Deterministic JSON and CSV tables for summaries, ranking, missed-positive reasons, per-policy sources/trials/cases/rankings, and optional per-pair diagnostics. Summary exports omit pair details from both JSON and CSV by default. No raw media or appearance embeddings exported. CSV text formula-trigger mitigation and null/blank ratio handling are explicit.
- No-overwrite new-directory export with serialized byte budget and last-written versioned manifest of filenames, sizes and SHA-256; strict bounded integrity verification rejects unexpected files, invalid paths, symlink entries and corruption. Hashes are not signatures or evidence authentication. No database or identity mutations.
- Added source-span schema 1 loader and scripts.export_reid_evaluation export/verify CLI with independently declared source scope. Generated and verified the synthetic example bundle; no real-data accuracy claim or calibrated threshold. See docs/REID_EVALUATION_REPORTING.md and docs/verification/PHASE_9_9_7.md.
- Linux Python 3.12.16 / PyTorch 2.16.0+cpu: 76 dedicated, 328 evaluation-related and 430 combined tests passed; full suite 2123 passed, 1 optional trusted pretrained OSNet test skipped, 1 unrelated AnyIO deprecation warning (44.85 seconds). Alembic upgrade/check successful on isolated PostgreSQL. Expected total Windows collection: 2124 (2048 + 76), or 2116 passed and 8 skipped if the earlier skip conditions remain unchanged.
- Requirements, existing model artifacts and migrations unchanged. Next planned subphase: 9.9.8 — Re-ID Evaluation Service and Integration.


## Phase 9.9.8 — Re-ID Evaluation Service and Integration (2026-12-22)

- Researcher confirmed Phase 9.9.7 on Windows: 76 dedicated, 328 evaluation-related and 430 combined tests passed; full suite 2116 passed, 8 skipped, 0 failed (2124 collected). The eight skips were explicitly identified: seven opt-in YOLO checkpoint tests (UBAAS_YOLO_WEIGHTS), one trusted pretrained OSNet export test (UBAAS_OSNET_WEIGHTS and UBAAS_OSNET_WEIGHTS_SHA256). Nine-payload sample export verified.
- Added a read-only database evaluation service for persisted local continuity review batches. It validates stored evidence and audit history, re-collects all observed person track spans across the original complete frame slice including empty frames, and requires exact candidate replay under the original policy before computing existing evaluation metrics, ranking, miss diagnostics and optional development/validation comparisons. Test split comparisons are prohibited; independent versioned reference required. Review decisions do not become ground truth, and evaluation writes no database records or identity assignments.
- Added optional database-local source provenance (project/video/session, batch, tracking and detection run IDs, frame range/step and existing batch fingerprint) to immutable research reports and JSON/CSV exports. Standalone reports retain previous export bytes/schema. Original candidate and reference fingerprints and evaluated spans digest support reproducibility but do not authenticate source data. Phase 9.8 did not hash every original span; replay cannot detect edits leaving the stored queue and counters unchanged. Caller remains responsible for slice alignment and reference independence.
- Linux Python 3.12.16 / PyTorch 2.16.0+cpu: 43 dedicated and 516 combined tests passed; full suite 2166 passed, 1 optional trusted pretrained OSNet test skipped, 1 unrelated AnyIO deprecation warning (42.34 seconds). Alembic upgrade/check successful on isolated PostgreSQL; previous example export verified. Expected Windows collection 2167, or 2159 passed and 8 skipped with the same optional-test configuration.
- No new requirements, migrations, model weights or real-data Re-ID performance claims. See docs/REID_EVALUATION_SERVICE.md and docs/verification/PHASE_9_9_8.md. Next planned subphase: 9.9.9 — Re-ID Evaluation Acceptance and Phase 9 Verification.


## Phase 9.9.9 — Re-ID Evaluation Acceptance and Phase 9 Verification (2026-12-22)

- Researcher confirmed Phase 9.9.8 on Windows: 43 dedicated and 516 combined tests passed; full suite 2159 passed, 8 skipped, 0 failed (2167 collected, 195.16 seconds). Seven genuine YOLO opt-in cases required UBAAS_YOLO_WEIGHTS and one trusted pretrained OSNet export case required UBAAS_OSNET_WEIGHTS and UBAAS_OSNET_WEIGHTS_SHA256; none were test failures.
- Added three cross-subphase workflow acceptance tests exercising native synthetic-checkpoint OSNet PT2 conversion/loading, original crop extraction and unit embeddings, bounded gallery and read-only matching, real PostgreSQL continuity source/persistence, independent reference evaluation despite contradictory researcher decisions, capped held-out reporting, repeated JSON/CSV exports and manifest integrity. Existing researcher Track/Subject links and observation state are preserved. Appearance scores remain separate from temporal/geometric continuity candidates; no automatic identity assignment or appearance/geometry fusion.
- Added scripts.verify_reid_acceptance to audit bounded local pytest JUnit evidence, check counters and required workflow/checkpoint cases, recognize the eight explicitly allowed optional skip reasons, reject missing/failed/errored cases and unexpected skips, and distinguish software acceptance from optional real checkpoint verification and research validation. Default software gate permits only known checkpoint skips; --require-checkpoints requires all eight genuine checkpoint cases to pass. The digest identifies submitted evidence, not its authenticity or proof of complete collection.
- Linux Python 3.12.16 / PyTorch 2.16.0+cpu: 24 dedicated checks, 659 Re-ID tests passed and 1 optional OSNet skip; full suite 2190 passed, 1 optional trusted pretrained OSNet test skipped, 1 unrelated AnyIO deprecation warning (50.01 seconds). Real YOLO opt-in 7 cases passed locally; software acceptance passed, checkpoint verification pending, research validation not assessed. Alembic upgrade/check successful on isolated PostgreSQL. Expected Windows collection 2191, or 2183 passed and 8 skipped with previous optional checkpoint configuration.
- No new requirements, migrations, model weights or production algorithms. See docs/REID_PHASE_ACCEPTANCE.md, docs/verification/PHASE_9_9_9.md and the local JUnit audit JSON. Engineering acceptance is separate from real pretrained-checkpoint verification and real-video scientific validation; do not claim either as complete if pending. Next planned stage after researcher confirmation: Phase 10.1 — Subject Lifecycle, within Subject and Track Management.


## Phase 10.1 — Subject Lifecycle (2026-12-22)

- Researcher confirmed Phase 9.9.9 on Windows: 24 dedicated tests, 659 Re-ID tests passed with one optional skip; full suite 2183 passed, 8 skipped, 0 failed (2191 collected, 205.80 seconds). JUnit software_acceptance passed, missing required tests and unexpected skips empty; genuine checkpoint verification pending and research_validation not_assessed. Alembic check successful. Scientific Re-ID validation remains outstanding.
- Added project-scoped SubjectService with immutable snapshots, explicit pseudonymous subject creation, lookup, deterministic bounded active/archived/all pagination, metadata updates, archive with reason/time and restoration. Numeric Subject ID is independent of tracker IDs, and current subject codes are unique within a project including archived records. New codes are trimmed, ASCII pseudonyms and case-sensitive; existing legacy values retained. Renaming frees the old code. Revision tokens and row locks reject stale concurrent writes; no-op updates preserve timestamps/version, database uniqueness ensures concurrent duplicate rejection and rollback.
- Additive migration 1010a1e00001 extends the existing subjects table with is_active, revision, archived_at and archive_reason. Database constraints enforce positive revisions and archive-state consistency. Existing rows become active revision 1 without rewriting their existing research IDs, codes, notes or relationships. Archived subjects retain Track/behavioural-event evidence; new archive-target links and annotations including implicit subject via Track are rejected through supported legacy paths. Referenced subject hard deletion is blocked through the repository; unreferenced legacy deletion and project/database administration retain existing behavior. The user-facing service has no hard-delete or automatic assignment operation.
- Revision is a concurrency token, not full change history or undo/redo. Restoring clears current archive reason/time; user authorization and global data-retention policies are separate. Full track assignment rules remain Phase 10.3; audit history/undo remain Phase 10.7. No automatic identity resolution, real person recognition, or new model dependencies.
- Linux Python 3.12.16 / PyTorch 2.16.0+cpu: 72 dedicated and 88 combined tests passed; full suite 2262 passed, 1 existing optional trusted pretrained OSNet test skipped, 1 unrelated AnyIO deprecation warning (49.96 seconds). Legacy record/track migration preservation, isolated downgrade/re-upgrade and Alembic check successful. Expected Windows collection 2263, or 2255 passed and 8 skipped with prior optional checkpoint configuration.
- No new requirements or model artifacts. Back up important databases; run python -m alembic upgrade head before tests. See docs/SUBJECT_LIFECYCLE.md and docs/verification/PHASE_10_1.md. Next: Phase 10.2 — Track Lifecycle.


## Phase 10.2 — Track Lifecycle (2026-12-22)

- Researcher confirmed Phase 10.1 on Windows: 72 dedicated tests passed; initial full suite 2255 passed and 8 known optional skips. After configuring existing local YOLO and compatible modern OSNet source checkpoints and OSNet SHA-256, the researcher reran the suite: **2263 passed, 0 skipped, 0 failed (220.25 seconds)**. All previously optional genuine checkpoint cases ran successfully on the researcher's machine; scientific validation on independent research footage remains outstanding.
- Added research TrackService with immutable project/video-scoped snapshots, explicit manual unassigned Track creation, get/list with bounded active/archived/all pagination, code/interval editing, archive with reason/time and restoration. Research Track IDs remain independent of algorithm tracking IDs and researcher Subject IDs. New intervals require known finite video duration and finite 0 <= start <= end <= duration; zero-length intervals supported. New codes use trimmed case-sensitive ASCII identifiers, unique per video including archived rows. Legacy identifiers, source metadata and intervals are not rewritten.
- Additive migration 1020a1e00001 adds track is_active, revision, archived_at and archive_reason plus a behavioural_events.track_id lookup index. Existing rows become active revision 1 while retaining every original ID, range, Subject and event relationship. Database check constraints enforce positive revision and consistent archive state. New interval changes cannot exclude any linked behavioural event, irrespective of approval status; conflicting updates and stale edits roll back. No-op updates preserve revision/time.
- Existing Track/annotation/event paths lock the Track to serialize interval/archive/relationship checks; annotation and legacy Track assignment use Track-before-Subject lock order. Archived Tracks preserve historical linked events and Subject relationships while blocking new/changed event links and new/changed Subject assignments. Legacy assignment advances revision on actual changes; unlinked/unreferenced legacy deletion remains compatible, linked/referenced hard deletion is blocked. No automatic identity assignment, import of tracker proposals, frame geometry editing, trajectory editing or cross-table DB triggers. Direct SQL/admin paths can bypass service rules; revision is not change history. Full researcher assignment/detachment belongs to 10.3; undo/redo to 10.7.
- Linux Python 3.12.16 / PyTorch 2.16.0+cpu: 94 dedicated and 182 combined tests passed; full suite 2356 passed, 1 existing optional pretrained OSNet test skipped (researcher's trusted checkpoint unavailable locally), 1 unrelated AnyIO deprecation warning (49.87 seconds). Legacy migration fixture preservation, isolated downgrade/re-upgrade and Alembic check successful. Expected Windows collection 2357, all passed if previously configured genuine checkpoint tests remain enabled and succeed; otherwise 2349 passed and 8 known skips under prior disabled configuration.
- No new requirements or model weights. Back up important databases; apply python -m alembic upgrade head before testing. See docs/RESEARCH_TRACK_LIFECYCLE.md and docs/verification/PHASE_10_2.md. Next: Phase 10.3 — Track-to-Subject Assignment and Detachment.


## Phase 10.3 — Track-to-Subject Assignment and Detachment (2026-12-22)

- Researcher confirmed Phase 10.2 on Windows: 94 dedicated tests (26.34 s), 182 combined tests (72.90 s), and **2357 passed, 0 skipped, 0 failed (236.38 s)** in the full suite. All eight previously opt-in checkpoint integrations ran; independent scientific validation remains outstanding.
- Extended project/video-scoped TrackService with explicit assign, reassign and detach operations. Every change requires confirmed=True, current Track revision, reviewer pseudonym and reason; reassignment/detachment require the expected existing Subject ID. Active Tracks and active same-project new Subjects only; an archived previous Subject can be detached or replaced. Invalid/no-change transitions, stale revisions or incompatible linked events are rejected. A Subject may have multiple Tracks within a project; overlap policy, split/merge and deeper integrity checks remain later phases.
- Assignment/reassignment rejects conflicts with any historical linked event's non-null Subject or scope, irrespective of event approval status. Detachment never alters event identities/Track links/times/approval; null historic event Subjects are not filled retroactively. New events infer the active assigned Subject through AnnotationService; direct Track-linked event create/update paths now serialize and validate scope/identity compatibility. No automatic Re-ID linking or silent event relabelling.
- Additive migration 1030a1e00001 creates track_assignment_decisions: previous/new Subject IDs, resulting Track revision, operation, reviewer ID, reason and timestamp. Link update, revision increment and journal insertion are atomic; bounded read-only immutable history is available even for archived Tracks. Existing relationships retained and no fictional audit backfill. Legacy assignment remains compatible before a decision exists, with scope/evidence guards; subsequent changes require TrackService. Legacy hard-deletion of reviewed Tracks or historically referenced Subjects is blocked. Historical Subject IDs are scalar snapshots, not SET NULL references. Service-level journal only: reviewer ID is not authenticated; direct SQL/admin actions and project/video deletion are not prevented; full revision history/undo/redo remains Phase 10.7.
- Linux Python 3.12.16 / PyTorch 2.16.0+cpu: 75 dedicated and 257 combined tests passed; full suite 2431 passed, 1 existing optional trusted pretrained OSNet test skipped (the researcher's source checkpoint unavailable locally), 1 unrelated AnyIO deprecation warning (57.79 s). Isolated PostgreSQL migration fixture preservation, downgrade/re-upgrade and Alembic check successful. Expected Windows collection 2432, all passed if the eight previously enabled checkpoint tests still succeed; otherwise 2424 passed and 8 known skips if all opt-ins are disabled.
- No new requirements or weights. Back up important databases and apply python -m alembic upgrade head before testing. See docs/TRACK_SUBJECT_ASSIGNMENT.md and docs/verification/PHASE_10_3.md. Next planned phase: 10.4 — Track Split and Approved Merge.


## Phase 10.4 — Track Split and Approved Merge (2026-12-22)

- Researcher confirmed Phase 10.3 on Windows: migration to 1030a1e00001 and Alembic check successful; 75 dedicated (36.66 s), 257 combined (150.77 s), and **2432 passed, 0 skipped, 0 failed (236.85 s)** in the full suite with all genuine checkpoint tests enabled. Independent scientific validation remains outstanding.
- Added transactional TrackEditService.split_track/merge_tracks requiring explicit researcher confirmation, pseudonymous reviewer/reason, current source revisions and unused output codes. Split produces two new manual Tracks at a strict interior time. Merge consumes two distinct positive-duration, nonoverlapping same-video Tracks with identical current Subject assignment (including null), under an explicit finite maximum temporal gap (default zero). Outputs inherit the active same-project Subject or null; no auto identity linking, overlap resolution or geometry/visibility interpolation. Source Tracks are archived, retaining original IDs, intervals, metadata, assignments and history; ordinary restore of consumed sources and legacy hard-delete/implicit changes of topology participants are blocked. Active result Tracks retain normal lifecycle and explicit assignment operations.
- All existing linked events are validated within their original source range/scope and checked for Subject consistency, irrespective of event approval status. Whole events move to the compatible result without duplicating or relabelling them; point events exactly at a split go right, events ending at the boundary otherwise go left. A straddling event, contradictory non-null Subject labels within an output or over-budget event count (>10,000) blocks the entire operation. Event IDs, labels, statuses, times, notes and other evidence remain unchanged except Track link and normal update timestamp. The merged envelope across an allowed gap does not claim continuous visibility or behaviour.
- Additive migration 1040a1e00001 introduces track_edit_operations and track_edit_event_moves, storing source/result IDs, consumed revisions, original result codes, input subject, range/cut or actual/allowed gap, researcher decision metadata, counts and per-event old/new Track links. Immutable scoped and paginated lineage reads, atomic edits and rollback; prior assignment decisions are retained without fictional backfill. Track locks in ascending ID order precede Subject/event locks; event repository update/delete now locks old/proposed Tracks before the event and rechecks the observed link to serialize with topology changes. Direct SQL/admin paths may bypass service rules. This is not an authenticated or tamper-proof ledger; full revision history/undo remains 10.7. Downgrade deletes provenance, not the edits.
- Linux Python 3.12.16 / PyTorch 2.16.0+cpu: 101 dedicated and 358 combined tests passed; full regression 2532 passed, 1 existing optional trusted pretrained OSNet test skipped, 1 unrelated AnyIO deprecation warning (64.63 s). Isolated PostgreSQL legacy/assignment preservation and populated journal downgrade/re-upgrade successful; Alembic check clean. Expected Windows collection 2533, all passed if the eight previously enabled checkpoint cases still succeed; otherwise 2525 passed and 8 known skips with opt-ins disabled.
- No requirement, checkpoint, model or previous migration changes. Back up important databases and apply python -m alembic upgrade head before testing. See docs/TRACK_SPLIT_MERGE.md and docs/verification/PHASE_10_4.md. Next: Phase 10.5 — Manual Bounding Box Creation and Correction.


### Phase 10.5 — Manual Bounding Box Creation and Correction

Research geometry service, revision journal and migration 1050a1e00001 added. Original detection/tracking data unchanged. CFR frame validation: 26 tests passed locally; PostgreSQL and full regression pending. Split/merge with saved geometry is blocked pending explicit transfer support. See docs/MANUAL_BOUNDING_BOX.md and docs/verification/PHASE_10_5.md.

## Phase 10.6

Baseline: 2560 tests passed on researcher workstation. Added independent visibility and continuity state decisions. See verification/PHASE_10_6.md for pending integration checks.


### Phase 10.7 — Bounding box revision undo/redo (partial)
Persistent compensating box revisions with optimistic concurrency and redo branch invalidation. Other research operations are not yet reversible. PostgreSQL and full regression acceptance pending. See docs/REVISION_UNDO_REDO.md.


## Phase 10.7 Part 2 — Track state undo/redo

Append-only state compensation journal; per-Track undo/redo, overlap-aware effective state resolution, revision protection. PostgreSQL and full regression pending. See docs/TRACK_STATE_UNDO_REDO.md.


## Phase 10.7 Part 3 — Track/Subject Assignment Undo/Redo (2026-12-22)

- Researcher-confirmed Phase 10.7 Part 2: 2601 passing tests, no failures or skips; previous database revision 1071a1e00001.
- Added TrackAssignmentRevisionService for explicit researcher-approved, per-Track LIFO undo/redo of assignment, reassignment and detachment. Original approval decisions remain unchanged. The shared Track revision is checked under lock; normal assignment after undo invalidates the redo branch without deleting journal entries.
- New additive migration 1072a1e00001 creates track_assignment_revisions and a same-Track composite foreign key to original decisions. Each compensation stores its actual before/after Subject IDs, target decision, reviewer, reason, revision and timestamp; link update, revision and journal append are atomic.
- Replayed history is checked before assignment edits. Active same-project target Subjects, linked event compatibility and archived/consumed Track protections remain enforced. Legacy/inherited assignments have no fabricated history. No raw tracker data, Re-ID proposals or behavioural annotations are modified.
- See [Track assignment undo/redo](TRACK_ASSIGNMENT_UNDO_REDO.md) and [verification](verification/PHASE_10_7_PART3.md). No new dependencies or weights. Lifecycle/split/merge undo/redo and unified history remain future work.
- Local verification: 64 dedicated tests passed (2.34 s); 490 related tests passed (21.90 s); full regression 2664 passed, 1 existing optional trusted OSNet checkpoint skip, zero failures (60.73 s). Real PostgreSQL predecessor migration, legacy assignment preservation, empty downgrade/re-upgrade, populated downgrade guard and Alembic check passed. Expected researcher Windows collection: 2665 tests; rerun with the previously configured genuine weights to confirm all pass.

## Phase 10.7 Part 4 — Track lifecycle and split/merge undo/redo (2026-12-22)

- Researcher-confirmed preceding phase: 2665 passing tests, no failures or skips, database revision 1072a1e00001.
- Added append-only lifecycle journalling and researcher-approved undo/redo for Track create (non-destructive archive), update, archive and restore. New normal edits invalidate redo; unrelated revision gaps limit lifecycle replay.
- Added split/merge compensation using original lineage and per-event mappings, stable Track IDs, all participant revision tokens, atomic locking and rollback. Later edits or incompatible evidence block compensation; no raw observations or research labels are rewritten.
- Migration 1073a1e00001 creates track_lifecycle_revisions and track_topology_revisions. Legacy hard deletion is blocked for reviewed or geometry/state-bearing Tracks. No dependency changes.
- See docs/TRACK_LIFECYCLE_TOPOLOGY_UNDO_REDO.md and docs/verification/PHASE_10_7_PART4.md. Geometry/state transfer, arbitrary event reassignment and unified cross-domain undo remain outside this phase.

- Local full regression: 2681 passed, 1 pre-existing optional trusted OSNet checkpoint skip, zero failures (62.46 s). Dedicated suite: 17 passed. Empty downgrade/re-upgrade, populated downgrade guard and Alembic metadata check passed. Expected Windows collection with all previously enabled checkpoints: 2682.

## Phase 10.7 Part 5 — Unified revision history and integration testing (2026-12-22)

- Researcher confirmed Phase 10.7 Part 4: 17 dedicated tests, 2682 full-suite tests passed, zero skips or failures, Alembic check clean; commit 00ef9c0.
- Added UnifiedRevisionService: one project/video-scoped, optionally Track/domain-filtered history projection across eight original journal streams (geometry, state, assignment, lifecycle and topology). Keyset pagination, stable timestamp/journal/ID ordering, immutable entries and JSON-compatible serialization; no duplicated journal or invented historical revision tokens.
- Explicit domain-selected undo/redo gateway delegates to existing transactional services and requires researcher approval and current entity revision tokens. Existing domain safety rules remain authoritative. Display chronology is not a global undo stack; cross-domain automatic rollback/rebase is intentionally not implemented.
- Added integration tests covering all domains, pagination, scope, serialization, validation and conflict preservation. No new dependencies or database migrations: head remains 1073a1e00001.
- See docs/UNIFIED_REVISION_HISTORY.md and docs/verification/PHASE_10_7_PART5.md.
- Local verification: 29 dedicated tests passed, 448 related tests passed, full regression 2710 passed and 1 existing optional trusted OSNet checkpoint skip (76.99 s), zero failures. Alembic check clean. Expected Windows collection with all previously enabled checkpoints: 2711.


## Phase 10.8 — Research Track Management Integrity Tests (2026-12-22)

- Researcher confirmed Phase 10.7 Part 5 on Windows: 29 dedicated tests (24.02 s), 448 related tests (94.63 s), and **2711 passed, 0 skipped, 0 failed (328.29 s)** in the full suite, with Alembic check clean and Git working tree clean (commit 2c764de).
- Added read-only PostgreSQL repeatable-read TrackIntegrityService, immutable diagnostic report and JSON CLI (scripts.audit_research_tracks). The scoped audit checks Track/Subject and event integrity, manual geometry, state/assignment/lifecycle journal replay, split/merge provenance and shared revision consistency; it does not repair or mutate data.
- Added 28 acceptance and integrity tests using the real PostgreSQL schema, covering a mixed research workflow, deliberate corruption, cross-video isolation, read-only snapshot, CLI, concurrent assignment versus annotation and protection of original detection/tracking/Re-ID evidence.
- Local verification: 28 dedicated tests passed (4.24 s), 554 combined tests passed (17.74 s), full regression 2738 passed, 1 pre-existing optional trusted OSNet checkpoint skip, zero failures (89.19 s); one unrelated AnyIO deprecation warning. Expected Windows collection with all previously enabled checkpoints: 2739.
- Alembic metadata check clean; no schema, dependency, model or checkpoint changes. Head remains 1073a1e00001. See docs/RESEARCH_TRACK_MANAGEMENT_INTEGRITY.md and docs/verification/PHASE_10_8.md. Audit is diagnostic, not exhaustive or tamper-proof; scientific validation remains separate.
- Next planned step: Phase 11.1 — Trajectory data models.


## Phase 11.1 — Trajectory Data Models (2026-12-22)

- Researcher confirmed completion of Phase 10.8 on Windows: 28 dedicated (26.12 s), 554 combined (91.70 s), **2739 passed, 0 skipped, 0 failed (299.34 s)** in the full suite, Alembic clean, Git clean (a886c4f).
- Added `Trajectory` and `TrajectoryPoint` ORM models and immutable `TrajectoryPointData` value object. One trajectory per research Track; current Subject/video are resolved from the Track. Unique frame per trajectory (including inactive points), finite image-pixel coordinates, nominal CFR time, explicit point source and optional inference confidence, source FKs to a tracking observation or historical research box revision, timestamps and positive revision counters.
- Added scoped read-only `TrajectoryRepository` with frame-keyset paging and metadata/source checks. Source validation is not identity confirmation; future approved ingestion/edit services must lock the Track and enforce these checks. No creation/editing service, point history, direction calculation, calibration or GUI is implemented yet.
- Extended Track evidence guards: legacy deletion, interval shrinkage, creation undo, split/merge and topology compensation preserve trajectory evidence; explicit trajectory transfer remains future work. Track archive and Subject reassignment/detachment retain points. Original detection/tracking/Re-ID evidence is not rewritten.
- Additive migration `1110a1e00001` (predecessor `1073a1e00001`): no backfill, legacy data preserved, empty downgrade supported, populated downgrade blocked. Back up important data and apply `python -m alembic upgrade head`. No dependencies or checkpoints changed.
- Local isolated PostgreSQL verification: 68 dedicated tests (3.10 s), 622 related tests (26.32 s), full regression **2806 passed, 1 pre-existing optional trusted OSNet skip, zero failures (82.19 s)**. One unrelated AnyIO deprecation warning. Predecessor migration, downgrade/re-upgrade, populated downgrade guard and Alembic check passed. Expected Windows collection with all previously enabled checkpoints: 2807.
- See docs/TRAJECTORY_DATA_MODELS.md and docs/verification/PHASE_11_1.md. Next: Phase 11.2 — Centre-point and direction calculation.


## Phase 11.2 — Centre-Point and Direction Calculation (2026-12-22)

- Researcher confirmed Phase 11.1 on Windows: 68 dedicated tests (19.27 s), 622 related (102.78 s), **2807 passed, 0 skipped, 0 failed (291.81 s)** full regression; Alembic clean, Git clean (266bee6).
- Added validated XYXY centre calculation and provenance-preserving point conversion; immutable motion policy and segment report with pixel displacement, Euclidean distance, elapsed time, average image-plane speed, direction and unit vector. Angles clockwise from image-right; stationary/near-stationary direction undefined. Missing frames break motion by default; explicit sparse-gap policy computes endpoint averages only, not interpolated observations.
- Added PostgreSQL read-only repeatable-read TrajectoryCalculationService: scoped preview of current approved research-box revisions, explicit completed tracking-run/local-tracker proposals (detection-associated observations only), and analysis of existing active points without overwriting manual coordinates. Frame-window and point limits, nominal CFR/source/geometry validation, strict ordering and provenance preservation. No new assignment, trajectory persistence, revision history or automatic identity approval.
- Local tests: 75 dedicated passed (2.31 s), 697 related passed (20.82 s), **2881 passed, 1 pre-existing optional trusted OSNet checkpoint skip, zero failures (71.04 s)** full regression. One unrelated AnyIO deprecation warning. Alembic check clean before and after tests. Expected Windows collection with all previously enabled checkpoints: 2882.
- No migration, requirements or checkpoint changes; head remains 1110a1e00001. See docs/TRAJECTORY_CENTRE_DIRECTION.md and docs/verification/PHASE_11_2.md. These are image-plane estimates, not real-world speed, body orientation, behaviour or scientific validation. Reviewed ingestion/editing and calibration remain later work.
- Next: Phase 11.3 — Entry and exit points.


## Phase 11.3 — Entry and Exit Points (2026-12-22)

- Researcher confirmed Phase 11.2 on Windows: 75 dedicated tests (24.05 s), 697 combined (121.74 s), **2882 passed, 0 skipped, 0 failed (314.52 s)** full regression; Alembic clean, Git clean (1055e0e).
- Added immutable endpoint scope/policy/evidence, observed fragments and gap reports. Extracts first and last observed points with source provenance, strict consecutive-frame fragments, gaps and missing-frame counts. Temporal video/window censoring, Track boundary flags and isolated points remain distinct from potential image-boundary entry and exit.
- Image-edge candidates require configurable near-edge band (default 5% of corresponding dimension) and adjacent inward/outward normal displacement (default at least 1 pixel and strictly positive). Multiple corner edges preserved; no interpolation, proof of physical crossing or automatic behavioural event. Internal gap endpoints are never entry/exit candidates, even when a separate motion policy permits sparse displacement.
- Added read-only TrajectoryEndpointService for current research box previews, explicitly selected completed tracking proposals, and existing active stored points. Endpoint analysis uses scope metadata added to the Phase 11.2 report in the same consistent database snapshot, retaining original source/Track revision and requiring no second read or write.
- Local tests: 63 dedicated passed (2.24 s), 760 combined passed (19.68 s), **2944 passed, 1 pre-existing optional trusted OSNet checkpoint skip, zero failures (74.38 s)** full regression. One unrelated AnyIO deprecation warning. Alembic check clean. Expected Windows collection with all previously enabled checkpoints: 2945.
- No migration, requirements or checkpoint changes; head remains 1110a1e00001. See docs/TRAJECTORY_ENTRY_EXIT.md and docs/verification/PHASE_11_3.md. Actual crossings, scientific validation, approved trajectory writes and geographic/calibrated analysis remain future work.
- Next: Phase 11.4 — Single and multiple trajectory visualisation.


## Phase 11.4 — Single and Multiple Trajectory Visualisation (2026-12-22)

- Researcher confirmed Phase 11.3 on Windows: 63 dedicated tests (15.91 s), 760 combined (99.29 s), **2945 passed, 0 skipped, 0 failed (341.40 s)** full regression; Alembic clean, Git clean (485ae3e).
- Added immutable same-video visual scene, deterministic per-scene Track colors, single/multiple selection and focused-track emphasis, separate layer toggles for paths, points, directions, start/end candidates, gaps and Track/Subject labels. Draw only consecutive fragments, no invented connecting lines; frame-prefix display excludes future point coordinates/cues and labels last observed frame rather than claiming continued observation.
- New read-only multi-Track visualisation service captures source evidence, Track code, current Subject and scope within one PostgreSQL REPEATABLE READ transaction; raw tracking proposals explicitly label Subject unconfirmed. Bound requests to 32 tracks, 10,000 points/Track and 50,000 total, reject duplicate Tracks and inconsistent scope.
- Added reusable offscreen-tested PySide6 TrajectoryView: aspect-fit viewport, original-sized QImage overlay, owned BGR-to-QImage conversion, selection by visible path/point hit testing, stale scene reset. Standalone interactive synthetic demo: python -m scripts.demo_trajectory_visualisation. This is not the final integrated GUI; no editing/annotation persistence or playback scheduler.
- Local tests: 50 dedicated passed (2.81 s), 810 combined passed (20.21 s), **2994 passed, 1 pre-existing optional trusted OSNet checkpoint skip, zero failures (80.80 s)** full regression. One unrelated AnyIO deprecation warning. Alembic check clean. Static and frame-background widget renders inspected locally. Expected Windows collection with all previously enabled checkpoints: 2995.
- No migration, requirements or checkpoint changes; head remains 1110a1e00001. See docs/TRAJECTORY_VISUALISATION.md and docs/verification/PHASE_11_4.md. Dense label collision avoidance and large-video performance benchmarking remain future work.
- Next: Phase 11.5 — Point editing and deletion.


## Phase 11.5 — Point Editing and Deletion (2026-12-22)

- Researcher confirmed Phase 11.4 on Windows: 50 dedicated tests (19.24 s), 810 combined (106.64 s), **2995 passed, 0 skipped, 0 failed (336.64 s)** full regression; Git clean at e10e098.
- Added researcher-approved TrajectoryPointEditService for stored manual points and explicitly accepted evidence centres, moving coordinates without changing frame/time, logical deletion and point restoration. One point per Track/frame including inactive points; active and consumed Track checks, scoped reads, and optimistic Track/trajectory/point revisions with ordered PostgreSQL row locks.
- Raw tracking observations, research boxes, Subject links and events are not overwritten. New evidence-backed points must match a current approved box or completed nominal tracking/detection evidence exactly. Moving a source-backed point changes its current source to manual while the before/after journal preserves provenance and references.
- Added trajectory_point_revisions (migration 1150a1e00001) with actor, reason, operation, snapshots, revision tokens and deferred evidence FKs. Legacy trajectory data is retained without fabricated history; populated journal downgrade is blocked.
- Added Qt integration helpers for original-image coordinate mapping, visible stored-vertex selection and stale-scene checks. The final mouse-drag editor and revision/recovery UI are not yet integrated.
- Dedicated tests: 30 passed; related tests: 840 passed. Migration upgrade/empty downgrade/re-upgrade and populated downgrade protection verified with real PostgreSQL. No new dependencies or checkpoint changes. See docs/TRAJECTORY_POINT_EDITING.md and docs/verification/PHASE_11_5.md.
- Full local regression: **3024 passed, 1 pre-existing optional trusted OSNet checkpoint skip, zero failures (80.59 s)**. Expected Windows with all previously enabled checkpoints: 3025 passed. Alembic check clean after the full suite.
- Next: Phase 11.6 — Trajectory revision and recovery.


## Phase 11.6 — Trajectory Revision and Recovery (2026-12-22)

- Researcher confirmed Phase 11.5 on Windows: 30 dedicated tests (27.80 s), 286 trajectory tests (35.90 s), **3025 passed, 0 skipped, 0 failed (328.45 s)** full regression; Git clean at e2a3d5c.
- Added TrajectoryRevisionService with immutable typed history, read-only historical reconstruction and preview, scoped researcher-confirmed recovery with expected Track/trajectory revisions and ordered point locks. History validates contiguous known versions, point identities and local revisions, operation transitions and evidence links. Legacy baseline is preserved without invented earlier versions.
- Recovery is a compensating append-only revision: all affected points receive new local revisions under one new Track/trajectory revision, old coordinates and visibility can be restored, points added after the target become inactive rather than erased. Prior versions remain available for explicit undo/redo via historical version selection. No-op and stale requests rejected; source evidence and Subject links remain unchanged.
- Migration 1160a1e00001 extends point history with recover operation and recovered_from_revision, preserving prior entries. Downgrade is blocked when recovery history exists. Verified fresh migration, previous-head upgrade, safe downgrade/re-upgrade and populated downgrade protection in real PostgreSQL.
- Results: 22 dedicated tests passed, 862 combined passed; Alembic schema check clean. Conservative whole-trajectory replay bound: 10,000 points / 100,000 journal rows. Explicit recovery API ready; graphical version browser/undo-redo toolbar remains future GUI integration. Service-layer journal is not a tamper-proof database audit log. See docs/TRAJECTORY_REVISION_RECOVERY.md and docs/verification/PHASE_11_6.md. No dependency or model changes.
- Full local regression: **3046 passed, 1 pre-existing optional trusted OSNet checkpoint skip, zero failures (86.79 s)**. Expected Windows with previously enabled checkpoints: 3047 passed.
- Next: Phase 11.7 — Calibration-aware movement analysis.


## Phase 11.7 — Calibration-aware Movement Analysis (2026-12-22)

- Researcher confirmed Phase 11.6 on Windows: 22 dedicated tests (49.70 s), 308 trajectory tests (69.34 s), **3047 passed, 0 skipped, 0 failed (335.16 s)** full regression; Git clean at ec65619.
- Added immutable versioned calibration descriptors scoped by project/video, original dimensions and frame interval, with explicit fixed-camera planar-scene confirmation, surveyed control landmarks, independent check landmarks and researcher-declared residual tolerance. Normalized DLT/SVD homography, control and held-out check residuals/RMSE, canonical SHA-256, degeneracy/horizon checks and control-hull restriction. Signed local metre axes; not geographic bearing.
- Added read-only calibrated movement reports preserving original pixel measurements. Ground-contact proposals from source box bottom-centres never count as confirmed; researcher independently reviews contacts on active stored frames with Track revision, reviewer and reason. Manual centres are not assumed contacts. Missing/out-of-region/out-of-interval contacts yield unavailable metric values. Stale or mismatched reviews rejected.
- Metric observed-pair distance (m), speed (m/s), local movement direction, stationary threshold, measured duration and coverage; no interpolation across disallowed gaps or claim of entire path distance from partial coverage. Pixel-only analysis retained when no calibration or reviewed contacts exists.
- Added offline validation CLI and synthetic versioned calibration JSON example (not a real calibration). Calibration and reports are explicit JSON/in-memory inputs/outputs, not persisted in a new DB table. No automatic calibration, lens correction or final GUI; real-scene accuracy must be independently assessed. No migration or dependency changes; head 1160a1e00001.
- Local dedicated tests: 45 passed; combined trajectory, Track, revision and DB regression: 907 passed. Synthetic CLI validated. See docs/TRAJECTORY_CALIBRATION.md and docs/verification/PHASE_11_7.md.
- Full local regression: **3091 passed, 1 pre-existing optional trusted OSNet checkpoint skip, zero failures (87.98 s)**; Alembic check clean. Expected Windows with previously enabled checkpoints: 3092 passed.
- Next: Phase 11.8 — Trajectory integration tests.


## Phase 11.8 — Trajectory Integration Tests

- Added four integration scenarios and six verifier cases. Local verifier/calibration suite: 34 passed; integration and full regression pending. Native Windows COM diagnostics must be investigated, not suppressed.


## Phase 12.1 — Behaviour domain interfaces

- Added immutable event drafts and snapshots, explicit validation status, and a storage-independent writer protocol.
- Added an adapter to the existing AnnotationService, preserving pending creation, project scope, inferred subject and caller-owned transactions. Approval is necessary but not sufficient for training eligibility.
- 27 dedicated tests passed locally (24 domain and 3 mocked adapter tests); PostgreSQL and full Windows regression pending. No schema or dependency changes. Phase 11.8 Windows: 3102 passed; native Qt diagnostic 0x8001010d remains unresolved.
- Next: 12.2 — Editable Ethogram definitions and shortcuts.


## Phase 12.2 - Editable Ethogram Definitions and Shortcuts

Added validated editable definitions, dimensions, optional exclusive groups, colours, project-scoped shortcuts, optimistic versions and event-time snapshots. Concurrent and sequential behaviours remain independent events. Legacy historical definitions remain unknown. PostgreSQL migration 1220a1e00001; no new dependencies. Full temporal conflict validation and GUI bindings remain future work. Local domain tests: 10 passed; database integration and migration verification pending.


## Phase 12.3 - Instantaneous and Duration-based Events

Added explicit temporal event constructors, derived event kind, half-open interval queries and scoped overlap predicates. Independent repeated and concurrent events retain subject/track links and pending review. No migration or dependency changes. Local: 56 unit tests passed (22 new); one PostgreSQL integration test pending because DATABASE_URL is unavailable. Windows baseline: 3142 passed; native Qt diagnostic remains open. Next: 12.4 Multi-subject Events.


## Phase 12.4 - Multi-subject Events

- Phase 12.3 Windows acceptance: 3165 passed, no skips; Alembic check clean at 1220a1e00001.
- Added immutable shared-event contracts and transaction-safe creation of one behavioural event with two or more distinct active research Subjects. New project-scoped event_subjects links preserve each person's independent identity and allow overlapping/repeated individual and shared annotations.
- PostgreSQL migration 1240a1e00001 adds a shared-event marker, project-scoped composite foreign keys, uniqueness, no scalar primary identity for shared events and deferred cardinality integrity. Legacy subject queries include shared events; archive retains history and physical subject deletion is guarded. Group-aware video/subject reads retain full membership and existing researcher approval applies to the whole event.
- No dependency changes. No per-participant track/role inference, automatic behaviour classification, participant mutation history or category exclusivity policy in this phase. Researcher-confirmed evidence remains required.
- Local verification: 61 dedicated, 208 combined and 3225 full tests passed; 1 opt-in trusted OSNet checkpoint skip and 1 upstream warning in full regression. Alembic check clean, empty downgrade/re-upgrade and populated downgrade refusal verified. Legacy record preservation and concurrent-delete integrity checked on real PostgreSQL. Windows acceptance pending (3226 expected with checkpoints enabled); prior native Qt diagnostic remains open.
- Details: [Multi-subject events](MULTI_SUBJECT_EVENTS.md), [Phase 12.4 verification](verification/PHASE_12_4.md). Next: Phase 12.5 — Distinct SOCIAL and GROUP operational definitions.


## Phase 12.5 - Distinct SOCIAL and GROUP operational definitions

- Phase 12.4 Windows acceptance: 3226 passed, no skips; Alembic check clean at 1240a1e00001, Git clean at 3121f49.
- Added a proposed versioned protocol: SOCIAL_V1 (observable directed interaction) and GROUP_V1 (observable group coordination or sustained joint activity). Spatial proximity, unconfirmed parallel movement and assumed affiliations are insufficient. The profiles are distinct non-exclusive dimensions; independently supported individual and shared events may coexist.
- Structured researcher-attested evidence includes profile-specific cues and an observation description. Both profiles require at least two identified active research Subjects; SOCIAL allows instantaneous or duration events, GROUP requires positive observed duration. Unidentified counterparts are not inferred. No scientific threshold or automatic classification is introduced.
- Explicit project-scoped install/preview via scripts.install_social_group_ethogram; versioned adoption of existing categories requires researcher action. Migration 1250a1e00001 adds nullable operational_profile and snapshot checks/binding trigger. Unprofiled historical events and existing custom categories remain untouched. Existing profile evidence is preserved on review and definition edits; group-aware revisions remain future work.
- Local verification: 87 dedicated, 295 combined and 3312 full tests passed; 1 trusted-pretrained-OSNet opt-in skip and 1 upstream warning in full regression. Alembic clean, empty downgrade/re-upgrade, populated downgrade refusal, pre-migration scalar/shared data preservation and legacy review after adoption verified. Windows target: 3313 collected with real checkpoints enabled; acceptance pending. Prior native Qt diagnostic remains open.
- No dependency changes, no change to identity linkage or automatic group recognition. The codebook is a proposed research protocol, not empirical validation. Details: [SOCIAL/GROUP definitions](SOCIAL_GROUP_OPERATIONAL_DEFINITIONS.md), [Phase 12.5 verification](verification/PHASE_12_5.md). Next: Phase 12.6 — Segment association.


## Phase 12.6 - Segment association

- Phase 12.5 Windows acceptance: 3313 passed, no skips; Alembic check clean at 1250a1e00001, Git clean at bce4bd8.
- Logical source-video time/location catalogue service with scoped create/list/edit/delete and read-only event-to-segment resolution. Unique full containment auto-associates ordinary and shared events; ambiguous, cross-boundary and missing matches remain unassigned. Explicit selection and opt-out are supported. Automatic point matching is half-open; explicit endpoints retain historical inclusive semantics. No physical video cutting, automatic event splitting, timestamp rebasing or location inference.
- Added migration 1260a1e00001: optional project/video-scoped segment association, composite FK, index, database guards and captured segment snapshot for newly linked events. Safe catalogue edits preserve historical snapshots; linked deletions, invalid bounds/video changes and unaudited reviewed-link modification are blocked. Existing legacy links retain their original ID and unknown snapshot; invalid historic data stops migration rather than being silently relabelled.
- Pending ordinary/shared association can be set or cleared without changing participants, operational evidence, timing or review status. Segment queries include ordinary/shared events, retaining entire membership. Full audited revisions are deferred to Phase 12.7.
- Local verification: 70 dedicated, 365 combined and 3382 full tests passed; 1 trusted-pretrained-OSNet opt-in skip and 1 upstream warning in full regression. Alembic clean, empty downgrade/re-upgrade, populated downgrade refusal, invalid historical link refusal and valid legacy link preservation verified. Windows target: 3383 collected with checkpoints enabled; acceptance pending. Prior native Qt diagnostic remains open.
- No dependency changes. Details: [Segment association](SEGMENT_ASSOCIATION.md), [Phase 12.6 verification](verification/PHASE_12_6.md). Next: Phase 12.7 — Validation and revision contracts.


## Phase 12.7 - Validation and revision contracts

- Added overlap diagnostics based on captured ethogram definitions, explicitly exclusive groups, half-open time/point semantics and shared subject or track identity. Independent concurrent and repeated behaviours remain valid. Pending conflicts and exact duplicates warn; exclusive conflicts with approved peers block managed approval.
- Added revision-aware researcher submission/adoption, approval/rejection, full ordinary/shared correction and forward-only historical recovery. Actor/reason/time, before/after content, captured ethogram/location/evidence, members, status, optimistic version and optional recovery source are journaled. Correct/restore return to pending and require fresh approval. Restore uses current valid catalogue references; it does not restore old approval or promise byte-identical historical snapshots.
- PostgreSQL migration 1270a1e00001 adds revision zero for legacy rows and an append-only event revision journal, protected writes and deferred state integrity. Legacy records retain their status until explicitly adopted. Managed writers use READ COMMITTED, caller-owned transactions and per-video serialization. Legacy APIs remain available for unmanaged events only; their writes do not implement this overlap policy. Track topology/cascade changes to managed events fail closed pending integration. No new dependencies, no automatic approval, no authentication or retention workflow.
- Local verification: 45 dedicated, 410 combined and 3427 full tests passed; 1 trusted-pretrained-OSNet opt-in skip and 1 upstream warning in full regression. Alembic check clean, empty downgrade/re-upgrade, populated downgrade refusal, pre-migration legacy preservation/adoption and concurrent competing managed approvals verified. Windows target: 3428 collected with checkpoints enabled; acceptance pending. Phase 12.6 Windows output not supplied; previous native Qt diagnostic remains open.
- Details: [Validation and revisions](BEHAVIOUR_VALIDATION_REVISIONS.md), [Phase 12.7 verification](verification/PHASE_12_7.md). Next: Phase 12.8 — Behaviour annotation integration tests.


## Phase 12.8 — Behaviour Annotation Integration Tests

- Added eight real-PostgreSQL cross-service workflows for sequential, repeated and concurrent behaviour, instantaneous points, SOCIAL/GROUP membership and evidence, exclusive conflicts, ethogram/location evolution, segment boundary semantics, scope/stale-write rejection, adoption/current approval and caller-owned rollback. Persisted journal chains, membership and deferred database integrity are checked using synthetic observations.
- Added a fail-closed acceptance runner (`python -m scripts.verify_behaviour_acceptance --output data/exports/phase_12_8_acceptance`) with a fresh report directory, explicit required modules/workflows, minimum collection, strict JUnit counter/identity checks, exit-code and native diagnostic detection; 18 verifier tests. The runner is local engineering evidence, not scientific validation or certification of completeness.
- Local software acceptance: 26 new tests passed, 418 behaviour acceptance tests passed (no skips), and 3453 full tests passed with one trusted-pretrained-OSNet opt-in skip and one upstream warning. Alembic checks clean before/after regression at 1270a1e00001. Windows collection target 3454; Windows acceptance pending; Phase 12.7 Windows output not supplied. No dependency, production-code or migration changes.
- Phase 12 backend software integration accepted locally. Managed revisions remain opt-in for legacy events, and current approval is only a prerequisite for dataset eligibility. GUI workflows, automated recognition, scientific field validation, authentication/retention and the prior native Qt concern remain outside this acceptance.
- Details: [Integration tests](BEHAVIOUR_ANNOTATION_INTEGRATION_TESTS.md), [Phase 12.8 verification](verification/PHASE_12_8.md). Next: Phase 13 — Manual Annotation Tools, 13.1 Subject and track selection.


## Phase 13.1 — Subject and Track Selection

- Added immutable, distinct selection contexts/choices/tokens for subject-only, assigned or unassigned track, and multiple subjects. Active project/video scope and inclusive recorded track interval at the playhead are enforced. No identity assignment or visibility inference is made; unavailable linked subjects block track selection.
- Added read-only catalogue and stale-target revalidation (subject/track revisions, assignment, metadata, scope and annotation interval). Optional caller-owned READ COMMITTED write handoff serializes managed video operations and locks Track then ordered Subjects. The existing managed annotation service retains final validation; selection is not authorization or approval.
- Added embeddable PySide6 selection panel, explicit Use selection, clear/reload/mode invalidation and standalone synthetic demo (`python -m scripts.demo_annotation_selection`). Optional live catalogue preview is read-only. Complete GUI/player integration, event editing and timeline controls remain later stages.
- Local software verification: 35 dedicated tests (18 pure contracts, 10 PostgreSQL, 7 Qt) and 311 related tests passed. No dependencies or migrations added. See [Subject and track selection](ANNOTATION_SELECTION.md) and [Phase 13.1 verification](verification/PHASE_13_1.md) for final full regression and limitations. Windows acceptance and research validation remain pending.
- Next: Phase 13.2 — Event Creation and Editing.

- Final local full regression: 3488 passed, one trusted-pretrained-OSNet opt-in skip, one upstream warning; Alembic clean before/after. Windows target: 3489 collected with checkpoints enabled, acceptance pending.


## 2026-12-23 — Phase 13.2 — Event Creation and Editing

- Implemented manual event commands and an atomic facade over the Phase 12.7 managed revision workflow. Selection/category/revision staleness rejected; no independent identity overrides. Creation and editing record pending researcher observations, including repeated/concurrent behaviour and distinct SOCIAL/GROUP evidence.
- Added reusable Qt form and standalone synthetic/live demo. The editor requires explicit identity selection on edits, handles ordinary and shared events, and avoids automatic legacy adoption. Approval/recovery/timeline and final GUI design remain later phases.
- Linux regression: 64 focused with selection, 340 combined, 3517 full passed, 1 existing optional trusted OSNet skip, 1 upstream warning. 29 new tests; 20 final-layout domain/Qt recheck passed. Alembic clean at 1270a1e00001; no new dependencies/migrations. Windows collection target 3518; not yet verified.
- Supplementary desktop design and deployment targets added to README: proposed Phase 18.0 shared design system, Phase 18 integrated workspace/themes, Phase 22.4 cross-platform builds and 22.8 clean-environment testing. These are plans, not shipped packages.
- Documentation: [Manual event editing](MANUAL_EVENT_EDITING.md), [Phase 13.2 verification](verification/PHASE_13_2.md). Next: Phase 13.3 — Timeline Event Operations.


## 2026-12-23 — Phase 13.3 — Timeline Event Operations

- Implemented detached timeline projections, deterministic subject/track lanes and overlapping subrows. Shared events retain one ID across participants. Timeline edits preserve event kind and content and create pending corrections with optimistic revision checks, existing managed locks and explicit segment/evidence policies.
- Added reusable PySide6 canvas and panel, event picker, filters, playhead request and numeric/drag proposal. Host owns commit. Synthetic demo does not persist; live project/video mode is explicit. Review/rejection, undo/redo, player synchronization and final desktop design remain later phases.
- Linux regression: 103 focused, 379 combined, 3556 full passed, 1 existing optional trusted OSNet skip, 1 upstream warning. 39 new tests; 30 final domain/Qt recheck passed after refinements. Alembic clean at 1270a1e00001; no new dependencies/migrations. Windows collection target 3557, not yet verified.
- Details: [Timeline event operations](TIMELINE_EVENT_OPERATIONS.md) and [Phase 13.3 verification](verification/PHASE_13_3.md). Next: Phase 13.4 — Batch Annotation and Keyboard Shortcuts.


## 2026-12-23 — Phase 13.4 — Batch Annotation and Keyboard Shortcuts

- Added immutable editable new-observation queues, bounded to one video and 100 drafts. Batch writer prelocks sorted tracks, subjects, categories and delegates to the existing versioned managed annotation path under one savepoint. No partial commit; no automatic approval or existing-event overwrites.
- Added focus-scoped shortcuts and reusable Qt queue and ethogram panels. Behaviour definition, name, dimension, colour, shortcut, exclusivity and active state are editable through version-checked commands. Deactivation is reversible and does not delete historical observation snapshots. Stable code and activated profiles remain protected.
- Extended README with cross-cutting editable management requirements for all relevant project, annotation, tracking, dataset/model, UI and configuration modules. This is a future acceptance target rather than current complete GUI support.
- Linux regression: 134 focused, 410 combined, 3587 full passed, 1 existing optional trusted OSNet skip, 1 upstream warning. 31 new tests; 44 final batch/ethogram recheck passed after refinements. Alembic clean at 1270a1e00001; no dependency/migration changes. Windows collection target 3588; acceptance pending.
- Details: [Batch annotation guide](BATCH_ANNOTATION.md), [Phase 13.4 verification](verification/PHASE_13_4.md). Next: Phase 13.5 — Notes and Confidence Fields.


## 2026-12-23 — Phase 13.5 — Notes and Confidence Fields

- Implemented independent keep/set/clear metadata commands, Unicode note validation, optional finite confidence, detached snapshots and read-only confidence filters. Historical retained notes are not truncated.
- Added metadata-only corrections through the managed revision journal with scope/revision checks, actor/reason, pending review and preserved interval/identity/ethogram/segment/evidence. No automatic approval or unmanaged adoption.
- Added reusable Qt panel and synthetic/live demo. The host owns transaction commit; confidence filters are display-only. Full desktop integration and approval/recovery workflows remain later phases.
- Linux regression: 42 new cases; 176 focused, 452 related, 3629 full passed, 1 existing trusted OSNet skip and 1 upstream warning. Alembic clean before/after at 1270a1e00001; no dependency/migration changes. Windows collection target 3630; acceptance pending.
- Details: [Event metadata](EVENT_METADATA.md), [Phase 13.5 verification](verification/PHASE_13_5.md). Next: Phase 13.6 — Validation and Approval.


## Phase 13.6 — Validation and Approval

Managed review queue, explicit researcher decisions, stale revision checks, status-only reopening and standalone review panel. See docs/MANUAL_REVIEW.md and docs/verification/PHASE_13_6.md. Focused contract tests passed; live integration and full regression pending.


## Phase 13.7 — Undo/Redo and Revision History

Explicit event history comparison and recovery, latest-correction undo and immediate recovery reversal. Recovery creates a new pending revision with actor, reason and source revision. See docs/MANUAL_HISTORY.md. Target-platform integration verification pending.


## Phase 13.8 — Manual Annotation Integration Tests

Added strict acceptance runner and four cross-service PostgreSQL scenarios. Ten verifier tests and 31 review/history contract tests passed locally. Full regression, PostgreSQL and Qt acceptance remain pending on the target environment. See docs/MANUAL_ANNOTATION_INTEGRATION_TESTS.md.


## Phase 14.1 — Model-independent Behaviour Recognition Architecture

- Researcher-reported Windows Phase 13.8 full regression: 3675 passed in 390.75 s. Independent local Phase 13 acceptance: 287 passed, zero skips or missing modules.
- Added immutable source-window, multi-track observation, RGB/pose/context, model/version/vocabulary and multilabel candidate contracts. Track targets are not subject identity assignments. Independent per-class thresholds retain all raw candidates; no automatic approvals or training eligibility.
- Added pluggable recognition protocol, explicit project/model/version registry, active-catalogue compatibility helper, operational profile checks for SOCIAL/GROUP and deterministic source-input fingerprints. Provenance is in-memory only; the source/weights hashes are caller-supplied and their actual bytes must be verified by future loaders.
- Added synthetic interface demo and 73 contract tests. Local Linux isolated PostgreSQL/offscreen Qt full regression: 3747 passed, 1 existing trusted OSNet opt-in skip, 1 upstream warning, 112.44 s. Alembic clean before/after; Windows collection target 3748, acceptance pending. No new dependencies, migrations or actual trained behaviour models.
- See [Behaviour recognition](docs/BEHAVIOUR_RECOGNITION.md) and [Phase 14.1 verification](docs/verification/PHASE_14_1.md). Scientific accuracy not assessed.
- Next: 14.2 — Subject-centred clip and pose extraction.


## Phase 14.2 — Subject-centred clip and pose extraction

- Researcher-reported Windows Phase 14.1 regression: 3748 passed in 394.90 s.
- Added revision-bound, project/video-scoped, read-only clip plans from active researcher-managed bounding boxes, including explicit gaps, visibility and identity-state recovery. Source video hash, nominal FPS and frame dimensions are checked during sequential decode; confirmed CFR input is required.
- Added bounded frame sampling, aspect-preserving RGB crops, optional multi-track union context, pluggable pose extraction with schema/keypoint confidence validation and Phase 14.1 recognition-window integration. No synthetic observations replace missing targets. The included pose backend is a synthetic test double only; genuine YOLO-Pose/temporal model inference remains scheduled for Phase 14.4.
- Added synthetic CLI example, 44 automated tests and independent synthetic clip-to-recognition smoke check. Local Linux isolated PostgreSQL/offscreen Qt: 117 focused passed; full regression 3791 passed, 1 existing trusted OSNet opt-in skip, 1 upstream warning, 102.10 s. Alembic clean before/after, no dependency or migration changes. Target Windows expected collection: 3792; acceptance pending. Scientific model accuracy not assessed.
- Details: [Behaviour clip extraction](docs/BEHAVIOUR_CLIP_EXTRACTION.md) and [Phase 14.2 verification](docs/verification/PHASE_14_2.md).
- Next: 14.3 — Scikit-learn baselines.


## Phase 14.3 — Scikit-learn behaviour baselines

- Added independent Random Forest, Logistic Regression and SVM duration-window classifiers, reviewed-label contract, grouped leakage checks, held-out metrics and trusted model persistence. Added scikit-learn to the single requirements file. No database approval writes or migration.
- Local 92 focused tests passed; PostgreSQL setup unavailable, full regression pending. Synthetic demo only; scientific validation not assessed. See docs/BEHAVIOUR_BASELINES.md and docs/verification/PHASE_14_3.md.


## Phase 14.3 stability patch

Explicit group-disjoint SVM probability calibration replaces deprecated probability=True. Insufficient independent calibration groups are rejected; retrain old SVM artifacts. Windows native Qt COM and geometry diagnostics remain open; offscreen is diagnostic only. See docs/verification/PHASE_14_3_STABILITY.md.


## Phase 14.4 — YOLO-Pose and temporal model integration

Local trusted YOLO-Pose adapter and experimental single-track multi-label GRU, explicit missing-joint masks, reviewed-label training and group-disjoint validation. See docs/POSE_TEMPORAL.md. Seven focused CPU tests passed; real checkpoint, CUDA and full regression pending. Native Windows COM remains open.


## Phase 14.4.2 — Temporal checkpoint and local pose smoke test

Tensor-only GRU checkpoint save/load with SHA-256, explicit model specification and review references. Existing files are not overwritten. Optional local YOLO-Pose smoke test uses UBAAS_POSE_WEIGHTS and a blank RGB crop; it does not validate pedestrian pose accuracy. CUDA, real pedestrian inference and scientific validation remain pending. Native Windows Qt diagnostic remains open.


## Phase 14.5 — Compatible RGB video experiment
Added experimental TorchVision R3D-18 RGB adapter, strict observed clip preprocessing and masked multi-label loss. Random initialization only; VideoMAE and scientific validation pending. See docs/VIDEO_EXPERIMENTS.md and docs/verification/PHASE_14_5.md.


## Phase 14.6 - Confidence and Temporal Event Generation

Added configurable per-category hysteresis, trailing score smoothing, minimum duration, independent point and duration proposals, strict missing-gap boundaries and evidence provenance. No automatic approval. Overlapping duration evidence is rejected. Focused synthetic tests: 14 passed; full Windows regression and research validation pending. See docs/TEMPORAL_EVENTS.md.


## Phase 14.7 - Per-class event evaluation

Added scoped temporal IoU and point matching, explicit exhaustive review coverage, unknown exclusion, one-to-one matching and per-class/micro/macro metrics. See docs/PER_CLASS_EVALUATION.md. Dedicated tests: 20 passed; full regression pending. Research validation not assessed.


## Phase 14.8 - Prediction Provenance

Content-addressed recognition and temporal proposal snapshots, explicit caller metadata, exclusive file creation and trusted-digest verification. Predictions remain unapproved. See docs/PREDICTION_PROVENANCE.md. Standalone tests passed; integration and scientific validation pending.


## Phase 15.1 — Review Queue

- Windows Phase 14 regression: 3876 passed; 201 focused chapter tests passed.
- Added bounded project-scoped in-memory temporal proposal queue with immutable provenance, duplicate protection, FIFO pagination and filters. No automatic approval or training eligibility.
- 17 local focused tests passed; Windows full regression pending. No migration or dependency changes. Persistence and decisions remain future work. See docs/LEARNING_REVIEW_QUEUE.md.


## Phase 15.2 - Uncertainty, Diversity and Importance Scoring

Added configurable read-only review ranking, uncertainty boundary, video/category coverage proxy, category importance and stable FIFO ties. No automatic approval or training. See docs/LEARNING_PRIORITY.md and docs/verification/PHASE_15_2.md. Local focused integration: 35 passed; full Windows regression pending.


## Phase 15.3 - Researcher review actions

# Review actions (15.3)

ReviewQueue.decide requires explicit confirmation, reviewer, reason, action and expected_revision (zero initially). ACCEPT, REJECT, CHANGE, UNCERTAIN and SKIP remove an item from the pending ranking; REOPEN returns it to pending. Snapshot defaults to all records for backward compatibility; pending_only=True selects pending items. history returns immutable decisions with UTC timestamps. Duplicate enqueue does not reopen. Concurrent decisions at the same revision permit only one writer. History is capped at 1000 decisions per item.

CHANGE requires Correction(category_id, start, end, definition_version). It preserves project, video and tracks and is restricted to the original proposal interval and model label catalog, compatible event kind and target cardinality. Wider edits, new categories, participant changes and operational evidence validation require annotation services. ACCEPT/CHANGE are review decisions, not approved annotations. REJECT does not establish a negative training label. All decisions remain ineligible for training until later eligibility checks. Reviewer identity is caller-supplied, not authenticated. Queue and history are volatile; database persistence, GUI and annotation integration remain open.

Verification: 57 focused tests passed (22 new); full Windows regression pending. No new dependencies or migrations.

## Phase 15.4 — Approved-label Eligibility
Added a read-only matching gate for current ACCEPT/CHANGE decisions and supplied approved annotation evidence. Checks review revision, project, video hash, tracks, category definition and exact interval. Reject/uncertain/skip/reopen never qualify. A successful match is not training authorization: trusted database adapter, annotation freshness, subject resolution, operational evidence and dataset quality checks remain required. No migration or dependency changes. Local reconstructed chapter 15 suite: 77 passed (20 new). Windows regression pending.


## Phase 15.5 — Active Learning Experiments

Added synthetic binary active learning benchmark with five acquisition strategies, fixed development evaluation, group/video leakage checks, budgets and learning curves. Local isolated tests: 16 passed; synthetic demo executed. Windows regression pending. No new dependencies or migrations. Real approved dataset integration and scientific validation remain open. See docs/LEARNING_EXPERIMENTS.md.


## Phase 15.6 - Training and Evaluation Orchestration

Added synthetic offline binary training and independent development evaluation, immutable run reports and leakage checks. No automatic approval or production training. 15 new tests; 108 learning tests passed locally. Windows regression pending. See docs/LEARNING_ORCHESTRATION.md.


## Phase 15.7 — MLflow Tracking

Added local SQLite MLflow tracking for offline training reports, parameters, metrics and JSON artifacts. No model approval or activation. See docs/LEARNING_MLFLOW.md. Six mock tests passed; real MLflow integration awaits target verification.


## Phase 15.8 — Model Approval, Versioning and Rollback

Adds a process-local, project/model-family scoped offline registry with immutable reports, SHA256 compatible with MLflow report tags, explicit registration, approval/rejection, activation and rollback, optimistic revisions and UTC decision history. Approval requires the configured F1 criterion; activation is separate. Rollback targets an older previously active approved version. No production authorization, persistent registry, MLflow registry integration, authenticated reviewers or real-data validation. Rejected versions remain historical. No dependency or migration changes.


## Phase 16.1 — Dataset manifests and sample references

Windows phase 15.8 regression confirmed: 4007 passed. Added immutable project-scoped sample references and canonical JSON manifests with SHA256, event revision, video hash, subject/track IDs, category definition version and timestamps. One reference per event per manifest; simultaneous labels use separate event IDs. References are not approved training data. No database extraction, media copying, splitting, persistent version registry or training authorization. No new dependencies or migration. 20 dedicated tests passed locally; Windows regression pending (4027 expected). See docs/DATASET_MANIFEST.md.


### Phase 16.2 — Approved Annotation Extraction
Read-only PostgreSQL snapshot adapter, current managed approval matching, conservative subject/track checks, video hashing and exclusion reports. No automatic training authorization. Local row-adapter and manifest tests: 40 passed; live PostgreSQL verification pending. See docs/DATASET_EXTRACTION.md.


## Phase 16.3 — Clip and Pose Dataset Preparation

Added manifest-bound RGB/Pose preparation using existing ClipPlan and extractor, explicit CFR event ranges, track/source checks, coverage and provenance. Positive labels only; no training authorization. 12 new tests; 52 dataset tests passed locally. Real decoder/pose integration and persistent dataset export remain pending. No new dependencies or migrations.


## Phase 16.4 — Video, Subject and Independent-range Splitting

Implemented deterministic group-preserving train/validation/test reference splitting, configurable ratios, seed and temporal gap, manifest-bound fingerprint and explicit insufficient-group failure. See docs/DATASET_SPLITTING.md. No training authorization or new dependencies. 21 new tests; full regression pending.


## Phase 16.5 — Leakage Checks

Independent reference partition audit with immutable findings, SHA256 report, membership and identity checks, source hash and temporal conflict detection. Shared source warnings in non-video modes; no automatic training authorization. See docs/DATASET_LEAKAGE.md and docs/verification/PHASE_16_5.md.


## Phase 16.6 — Class Distribution Analysis

Added version-aware positive-event counts, point-event counts, summed durations, distinct research subjects and source hashes, rare/absent class reporting and partition imbalance statistics. Optional split requires passing independent leakage audit. Immutable JSON report with SHA256; no training authorization. 17 new tests, 98 combined passed locally. No new dependency or migration. Co-occurrence and actual clip coverage remain separate tasks.


### Phase 16.7 — Dataset Versioning and Provenance

Hash-linked reference bundles, explicit researcher confirmation, event changes, fresh leakage and distribution reports, exclusive JSON export. No automatic training authorization or persistent registry. See docs/DATASET_VERSIONING.md.


## Phase 16.8 — Dataset Validation Tests

Added five cross-stage integration tests and an explicit chapter 16 acceptance verifier with log, JUnit XML and JSON evidence. Local chapter suite: 129 passed. Windows regression and scientific validation remain separate. No dependency or migration changes.


## Phase 17.1 — Behaviour Frequency and Duration

Added versioned-class event counts, positive-duration descriptive statistics, per-video and per-subject interval unions, concurrent video duration, explicit observation coverage and rates, canonical JSON and SHA256 provenance. See docs/BEHAVIOUR_FREQUENCY.md and docs/verification/PHASE_17_1.md. No new dependencies or migrations. Local verification: 42 passed; Windows full regression pending.


## Phase 17.2 — Subject-level Summaries

Added subject-level event, duration, concurrent-class and participation statistics with explicit subject observation exposure and immutable JSON provenance. Group events counted once per participant; group track ownership not inferred. See docs/SUBJECT_SUMMARY.md. 18 new tests; 60 combined passed locally; full regression pending.


## Phase 17.3 — Spatial Segment Comparisons: explicit sample-hash assignments, nonoverlapping observation windows, per-segment frequency/duration, zero counts, rates and unassigned events. Half-open point boundaries; no automatic assignment, geographic inference or database validation. 17 new tests; 77 combined passed locally. No dependencies or migration. Full Windows regression pending.


### Phase 17.4 — Temporal Distributions

Implemented `src/analysis/temporal_distribution.py` with explicit video-relative bin edges, half-open observation windows, union exposure, onset and active-event counts, clipped event durations, distinct subjects, versioned classes, concurrent video duration and tied peak onset bins. Reports are immutable, canonical JSON with SHA256; never training authorization.

Rates use observed video-seconds, not person-time. Missing exposure yields null rates. Events must be fully covered; terminal point events are rejected. Multiple videos are pooled by elapsed time, not synchronized clock time. Zero counts refer only to manifest contents. Duration sums may overlap. Observation and approval freshness are not independently verified. No wall-clock mapping, inference, GUI, database changes or dependencies. Work and report size are bounded at one million bin contributions/cells respectively; large datasets require further benchmarking.

Verification: 22 new tests; 99 combined tests passed with FutureWarning treated as error. Full Windows regression expected 4215, not executed here.


### Phase 17.5 — Trajectory and Entry/Exit Analysis

Added read-only trajectory summaries, conservative endpoint candidates, gap-aware pixel movement and optional independently checked metric movement from reviewed ground contacts. See docs/TRAJECTORY_SUMMARY.md and docs/verification/PHASE_17_5.md. No dependency or migration changes.


## Phase 17.6 — Social Interaction Analysis

Phase 17.6 adds versioned SOCIAL/GROUP descriptive summaries from DatasetManifest. Explicit category/version mapping is required. SOCIAL edges represent shared event membership, not verified dyadic ties; GROUP has no pair projection. Density uses participating subjects only. Durations are summed and unioned per video for participants and edges; point events count but contribute no duration. Empty configured classes are retained. No observation rates, database approval refresh, spatial comparison, or scientific validation. Maximum one million membership/pair contributions. No new dependencies or migrations.


## Phase 17.7 — Heatmaps and Research Plots

Added bounded image-coordinate point-count heatmaps, versioned class filtering, headless PNG/SVG frequency, duration and temporal plots, source hashes and exclusive export. No inferred occupancy or metric density. See docs/RESEARCH_PLOTS.md and docs/verification/PHASE_17_7.md. No dependency or migration changes.


## Phase 17.8 - Statistical and Coordinate Validity Checks

Added read-only reproducibility audits for all seven analysis report types, canonical byte comparison, optional expected SHA256 and explicit scientific-validation limitations. 22 new tests; reconstructed subset 209 passed. Full Windows regression pending. No new dependencies or migrations. See docs/ANALYSIS_VALIDITY.md and docs/verification/PHASE_17_8.md.


## Phase 18.0 — Video-first Research Workflow and GUI Architecture

Inspected the supplied Phase 17.8 Git archive at
f124a785fa63185f49086b846ace9335a0229973. Retain existing research services and
widgets, and integrate through explicit scope and feature presenters. Added
src/gui/workspace, 39 focused tests, synthetic demo and architecture/roadmap
documents. Local pure suite passed; full suite deferred to Phase 18.1 to avoid
contaminating researcher DB/storage. No dependencies or schema changes.


## Phase 18.1 — Database Isolation and Application Configuration

Fail-closed test DB and storage isolation, dedicated Docker service, real server identity checks, and pre-collection protection. Fresh local PostgreSQL 16.2 migration through 1270a1e00001 succeeded.

See [verification](verification/PHASE_18_1.md).


## Phase 18.2 — Professional GUI Design System

An original Qt design system with light/dark/system palettes, keyboard focus, disabled controls and adjustable font size. Theme state is applied at application level; persistent shell preferences follow.

See [verification](verification/PHASE_18_2.md).


## Phase 18.3 — Main Window and Dockable Workspace

One PySide6 main window, named movable dock panels, menus and toolbar, persistent layout, reset, theme choices and a single workspace controller. Launch python -m src.gui.desktop. Fixed Qt enum conversion discovered by the mode-switch test.

See [verification](verification/PHASE_18_3.md).


## Phase 18.4 — Project Management

Persistent project catalogue with revision-based edit conflicts, non-destructive archive/restore and a project dock for creation, filtering, opening and editing by name. Migration 1840a1e00001.

See [verification](verification/PHASE_18_4.md).


## Phase 18.5 — Video Import and Media Management

Real OpenCV media import, scoped video catalogue, byte SHA256 identity, non-destructive archive/restore and managed-storage relink of identical content. Existing missing legacy videos without verifiable bytes cannot be relinked automatically. Migration 1850a1e00001.

See [verification](verification/PHASE_18_5.md).


## Phase 18.6 — Research Scope and Study Configuration

Named project/video display and a persisted researcher identifier validated before research commands. Identity label is not authentication; video frame authority still comes from decoder in 18.8.

See [verification](verification/PHASE_18_6.md).


## Phase 18.7 — Project Explorer and Research Data Browser

Scoped, searchable read-only tree for subjects, versioned ethogram names, tracks, events and segments. Controls refresh explicitly and cap each group at 1,000 records. Scope or research changes clear obsolete entries.

See [verification](verification/PHASE_18_7.md).


## Phase 18.8 — Advanced Video Playback and Navigation

Registered-video viewer uses existing OpenCV engine, verified content hash when available, metadata comparison and explicit CFR assumption. Playback, speed, frame seeking, stepping, loop and frame/time status all share the workspace controller. Native VFR timing and background decode are not implemented.

See [verification](verification/PHASE_18_8.md).


## Phase 18.9 — Interactive Video Canvas Pan and Zoom

QGraphicsView original-pixel canvas with cursor-anchored zoom, drag pan, fit/reset and fullscreen. Transforms persist across same-sized decoded frames and remain separate from research coordinates.

See [verification](verification/PHASE_18_9.md).


## Phase 18.10 — Interactive Selection and Bounding Box Editor

Frame-bound rectangle drafts in original image coordinates; mouse drawing, drag/move, corner resize, preview and Delete/Escape, with clipped bounds and stale-context rejection. Drafts are deliberately not persisted until the track lifecycle stage.

See [verification](verification/PHASE_18_10.md).


## Phase 18.11 — Overlay and Visualization

Togglable observed research boxes, stable track colours/labels and recent observed centre paths. Missing frames break paths rather than creating implied positions. Overlays read scoped active PostgreSQL geometry and remain independent of rectangle drafts.

See [verification](verification/PHASE_18_11.md).


## Phase 18.12 — Advanced Canvas Tools and Linked Crop View

Linked magnified crop and pixel width/height/diagonal readout. The auxiliary view follows the same decoded frame and clears on draft change. Independent multi-camera synchronization and calibrated rulers are not supplied.

See [verification](verification/PHASE_18_12.md).


## Phase 18.13 — Interactive Subject Management

Subject dock reuses SubjectService and AnnotationSelectionService for create, edit, archive, restore, explicit current-frame selection and clearing identity. Researcher-controlled identity remains distinct from algorithm detections.

See [verification](verification/PHASE_18_13.md).


## Phase 18.14 — Dynamic Track Lifecycle

Atomic Start Track creates the research Track, first observed box and optional approved Subject assignment in one outer transaction using existing services. Persistent capture journal separates open/closed state, observed final box, lost and video-end reasons. Save keyframe advances interval; final exit requires visible geometry. Split/merge and advanced topology UI remain unconnected. Migration 18140a1e0001.

See [verification](verification/PHASE_18_14.md).


## Phase 18.15 — Manual Tracking and Keyframe Interpolation

Persistent reviewed box correction/delete/restore and undo/redo via existing services, with capture boundaries protected. Linear interpolation is a dashed non-authoritative preview only, limited to bracketed short gaps without visibility uncertainty; no inferred observation is saved as observed.

See [verification](verification/PHASE_18_15.md).


## Phase 18.16 — Trajectory and endpoint inspection

The desktop can inspect observed centre points and gap-aware endpoint evidence, explicitly store a centre at the displayed frame, move it, delete or restore it using the existing revision-aware trajectory service. Multi-track plot editing and calibrated metric analysis remain outside this increment.

See [verification](verification/PHASE_18_16.md).


## Phase 18.17 — Logical spatial segments and calibration preview

Scoped creation and stale-safe editing of unreferenced logical segments, frame-time capture, and validation of a local independently checked planar calibration specification. Referenced segments cannot be altered by this panel. Polygon editing and persistent calibration history are not implemented.

See [verification](verification/PHASE_18_17.md).


## Phase 18.18 — Editable desktop ethogram

Integrates versioned project-scoped behaviour creation, editing, archival/reactivation, definition, dimensions, colour and shortcut metadata. SOCIAL and GROUP defaults can be explicitly installed. Actual shortcut dispatch is not implemented here.

See [verification](verification/PHASE_18_18.md).


## Phase 18.19 — Dynamic manual behaviour annotation

Existing selection and event-editing panels connected to scoped transactional save. Independent unsaved duration drafts survive frame navigation, require fresh explicit identity at the end, and support overlapping behaviour dimensions. Point, duration, participant, notes, confidence and operational evidence are handled by existing contracts. Drafts are process-local; persistent draft recovery and automatic shortcut dispatch remain pending.

See [verification](verification/PHASE_18_19.md).


## Phase 18.20 — Integrated multi-lane timeline

The existing lane-based timeline now displays scoped managed annotations and playhead, seeks the video, and saves reviewed time-only move/resize corrections as new pending revisions. The desktop uses tabified side docks and a bottom timeline. Splitting one event into two remains pending.

See [verification](verification/PHASE_18_20.md).


## Phase 18.21 — Review and history integration

Connects annotation review, validation findings, reject/approve/reopen and revision history to the selected video through existing services. Historical restore and undo/redo append pending revisions. Unsaved duration drafts require confirmation at application close. Batch review and complete acceptance remain pending.

See [verification](verification/PHASE_18_21.md).


## Phase 18.21.1 — Research Workspace Upgrade
Base archive: c636826399c55c3886c7389a4dc07ffafeb1e3df. This corrective candidate applies a substantial subset of the 148-entry researcher backlog before future GUI phases. The implementation and remaining scope are itemized in the verification CSV. The migration is additive. Only portable logic/export tests (15 passed) and syntax compilation were executed here. The database/Qt suite and actual researcher workflow must be verified on the user's isolated Windows environment. Do not treat this candidate as full Phase 18 or V2 completion.

## Phase 18.21.2 — Cumulative corrective candidate

Base is the Phase 18.21 archive, including the previous 18.21.1 candidate's source changes. Implemented the additional workflows described in `PHASE_18_21_2_RESEARCH_WORKSPACE.md`. The portable test suite passed 36 cases. Integration and operational validation are outstanding; see `verification/PHASE_18_21_2.md` and the updated 148-item matrix for open/partial work.

## Phase 18.21.3 — Workspace correction and continuity review (integration candidate)

Adds persistent timeline lane controls, observed-frame coverage, atomic batch
timeline corrections, explicit cross-domain recovery, A/B revision comparison,
observed track extension, audited subject attributes and conservative identity
split/merge, anchored interpolation controls, overlay profiles, and a desktop
review queue for existing continuity hypotheses. The original annotation and
research validation services remain authoritative. New Alembic head:
`18213a1e0001`. Portable acceptance: 52 cumulative cases passed. Windows
PostgreSQL/Qt integration, full regression, native GUI and real-model checks
remain pending. Not all backlog requirements are complete; see traceability.

- [Workflow and limitations](PHASE_18_21_3_RESEARCH_WORKSPACE.md)
- [Verification](verification/PHASE_18_21_3.md)
- [148-item status matrix](verification/PHASE_18_21_3_FIX_MATRIX.csv)

## Phase 18.21.4 — Cumulative corrective increment (candidate)

Adds explicit spreadsheet header mapping, definition catalogue browse and
multi-export, typed atomic subject field patches, conservative duration
partition, same-scope timeline view retention, scoped active behaviour labels,
quality filters/CSV, sequential review navigation, keyframe command registration,
and persisted time display preferences. No migration. 65 portable tests passed;
native integration and unresolved requirements remain gated.
See [workflow](PHASE_18_21_4_RESEARCH_WORKSPACE.md),
[verification](verification/PHASE_18_21_4.md) and
[FIX-001–148 matrix](verification/PHASE_18_21_4_FIX_MATRIX.csv).

## Phase 18.21.5 — Cumulative corrective increment (candidate)

Phase 18.21.4 predecessor accepted by reported Windows regression (4469 passed,
1 skipped, 67 subtests). Phase 18.21.5 implements additional keyboard,
Ethogram exchange, timeline, selection and geometry workflow improvements.
No database migration or model changes. 85 portable tests passed; new native
acceptance remains pending.

- [Workflow](PHASE_18_21_5_RESEARCH_WORKSPACE.md)
- [Verification](verification/PHASE_18_21_5.md)
- [148-item traceability](verification/PHASE_18_21_5_FIX_MATRIX.csv)
- [Remaining register](verification/PHASE_18_21_5_REMAINING.csv)

## Phase 18.21.6 — Consolidated workspace correction candidate

Based on user archive af4c608bcfdbf87276913f06598a996e1ae6eb4b.
Addresses repeated timeline operations with revision-bound absolute
interval drafts, atomic persistence and per-video session retention. Additional
workspace functions are documented in the assessment. Alembic head
18216a1e0001 adds optional video descriptions. 95 portable tests passed;
native PostgreSQL/Qt, real model and Windows regression remain outstanding.

- [Workflow](PHASE_18_21_6_RESEARCH_WORKSPACE.md)
- [Verification](verification/PHASE_18_21_6.md)
- [Twenty groups](verification/PHASE_18_21_6_GROUP_ASSESSMENT.md)
- [FIX-001–148 matrix](verification/PHASE_18_21_6_FIX_MATRIX.csv)

## 2026-12-28 — Phase 18.21.6 Hotfix 1

The researcher reported 4512 tests passed, 1 skipped and 92 subtests
passed for the prior Phase 18.21.6 candidate, plus 29 successful native
timeline checks. Feedback requested compact timeline controls, movable
proposal action toolbar/box and one-click geometry acceptance. This
hotfix implements those changes with the previous data safeguards.
Portable suite: 102 passed. New Qt/PostgreSQL tests and native acceptance
remain to be run on the Windows workstation. See
docs/verification/PHASE_18_21_6_HOTFIX_1.md.

## Phase 18.21.6 Hotfix 2 — Adaptive docked workspace

Based on user Git archive b08c4b250a30d3a0295a05b77f31a163c748a9a0.
The researcher requested genuinely resizable left/right/bottom docks and
a proportional video viewer. Shared scrolling dock hosts remove excessive
content-imposed minimums; native Qt separators, adaptive default sizes,
responsive controls and fit/manual video viewports address the request
without altering research state. The portable cumulative suite (105 cases)
and Qt5 compatibility smoke passed. PySide6 native and full regression are
pending on the workstation. See verification/PHASE_18_21_6_HOTFIX_2.md.

## 2026-12-29 — Native desktop packaging preview v0.3.1

- Base: Phase 18.21.6 Hotfix 2, commit 83377a5.
- Add native desktop builds without modifying research data models.
- Separate GUI startup from source development and isolated test configuration.
- Require explicit empty-schema confirmation, existing PostgreSQL server and
  writable data directory. No production DB mutation performed during verification.
- Tag-driven independent native builds and checksum-gated draft prerelease.
- Acceptance and known limitations: docs/verification/DESKTOP_RELEASE_0_3_1.md.
