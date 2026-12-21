# Phase 6.3.3 — Detection Persistence Service

## Purpose

This service is the orchestration layer between model-independent inference,
run provenance and the existing detection repository. It owns short database
transactions, state transitions and persisted progress. It does not own
inference, video decoding, frame selection, cancellation polling, tracking,
identity approval or evaluation. Those belong to subsequent components.

    YOLODetector / another DetectorInterface
        -> DetectionService.detect(FrameInput)
        -> DetectionResult
        -> DetectionPersistenceService.save_result/save_results
        -> DetectionRepository
        -> PostgreSQL detection_runs / detection_frames / detections

## Provenance

`src.detection.provenance.DetectionRunProvenance` supports any model backend.
Use the actual backend, model name/version, configuration, environment,
timestamp basis and optional weights/source SHA-256 values.

The optional `capture_yolo_provenance(config, source_path=..., model_version=...,
timestamp_basis=..., runtime_details=...)` helper:

- Computes SHA-256 of local checkpoint and optional source file in 1 MiB chunks.
- Uses the resolved checkpoint basename, matching YOLODetector.model_name.
- Defaults model version to the checkpoint digest prefixed by sha256:.
- Captures normalized detector settings and installed versions of Ultralytics,
  PyTorch, TorchVision, OpenCV and NumPy, plus Python/system/machine.
- Records supplied runtime details separately from requested configuration.
  In particular, configured device is not proof of the effective GPU/CPU.
- Fails if a supplied file cannot be read; never downloads or executes a model.
  The caller must pass the actual checkpoint and actual imported video file
  and ensure the files are not changed between hashing and inference. Hashes
  are provenance, not a signature, safety guarantee or verification of file
  immutability. Use trusted weights. The service does not automatically compare
  the supplied source path with the imported database path.
- Stores only metadata/hashes, not image, video or model binary data.
  Absolute checkpoint paths are not recorded by the helper. Do not put
  secrets or unnecessary personal data in runtime details.

The existing repository validates and snapshots metadata as JSONB at run
creation. Configuration/settings and version metadata remain unchanged by
the service after creation. Actual decoded PTS, dataset/annotation version
and effective-device instrumentation can be supplied by later components.

## Run lifecycle

| From | Allowed transition |
| --- | --- |
| pending | running, cancelled |
| running | completed, failed, cancelled |
| completed / failed / cancelled | none |

Every service state change locks and refreshes the same run row as repository
writes. Starting stores UTC started_at. Terminal transitions store UTC
finished_at no earlier than started_at. Pending cancellation records equal
start/finish times (zero-duration lifecycle, not inference). The schema already
requires a start time if a finish exists. Terminal state is immutable through
this service. A new execution gets a new run ID rather than modifying old raw
predictions.

Only running runs accept service writes. The lower-level repository's
pending/running compatibility contract from 6.3.2 is unchanged; production
orchestration should go through this service.

## Public API

Construct `DetectionPersistenceService(SessionLocal, max_batch_size=128)`.
The factory must return a fresh SQLAlchemy Session each time; never inject or
share a live Session. A service operation creates, commits/rolls back and
closes its own session. Returned immutable value objects contain IDs/state
rather than attached ORM rows.

| Operation | Behavior |
| --- | --- |
| `create_run(video_id, provenance)` | Commit a pending run |
| `open_run(video_id, provenance)` | Atomically create and start a run |
| `start_run(run_id)` | Start a pending run |
| `complete_run(run_id)` | Complete a running run |
| `fail_run(run_id)` | Fail a running run |
| `cancel_run(run_id)` | Cancel a pending or running run |
| `save_result(run_id, result)` | Commit one result; return SavedDetectionFrame |
| `save_results(run_id, results)` | Atomically commit a bounded list/tuple; return ordered receipts |
| `get_summary(run_id)` | Persisted progress snapshot, or None for absent run |
| `managed_run(video_id, provenance)` | Context manager; create/start then finalize based on exit |

Summary uses one SQL statement for consistent run state, processed frame
count, total raw detection count, empty-frame count, total detector-reported
processing time and maximum saved source frame index. Maximum frame index is
not the count or last commit order. The service does not assert contiguous
coverage, percentage, total video duration, source frame count or wall-clock
runtime. Completed means the caller successfully finished the intended work
(for example a sampled run), not that every frame of a video was processed.

## Batch and error semantics

- Maximum batch size defaults to 128 and is configurable. Empty batches,
  generators and oversized batches are rejected. The caller should buffer
  bounded batches outside the database transaction.
- Each batch commits all its frames or none; successful previous batches
  remain durable even when a later batch fails or a run is cancelled.
- Duplicate frame keys are rejected, not silently retried or overwritten.
  A concurrent writer and a terminal transition use the same parent row lock.
- Explicit methods propagate errors (repository validation, duplicate or
  missing-run errors, service InvalidDetectionRunStateError, database errors).
  An explicit failed batch does not itself mark a run failed: the caller may
  fix/retry it, or explicitly fail/cancel the run.
- Managed runs complete on normal exit; DetectionRunCancelled or
  KeyboardInterrupt marks cancelled and re-raises; other Exception results
  mark failed and re-raise the original. Do not manually finalize a run
  inside its managed context.
- If finalization itself fails, the original exception is retained and receives
  a note identifying the run and the uncertain terminal state. Inspect the
  actual database state before any retry. The schema has no error-message
  column, so exception detail stays with the caller; no secrets/error text
  are written into configuration or environment. Power loss, process kill,
  SystemExit, and an unavailable database can leave a running run. Automatic
  crash recovery, heartbeat, retry/resume protocol and error-history storage
  are not implemented in this phase.
- SQLAlchemy/PostgreSQL transactions here are not held open across inference
  or file hashing. Avoid parallel writes using a shared Session or mixing
  another model/version into the same run.

## Usage example

```python
from src.database.connection import SessionLocal
from src.detection import (
    YOLODetector, YOLODetectorConfig, DetectionService,
    capture_yolo_provenance,
)
from src.services import DetectionPersistenceService

# Use actual imported video_id and video_path, configured trusted local weights,
# and decoded FrameInput objects produced by the caller.
config = YOLODetectorConfig(model_path=weights_path, device="cpu")
provenance = capture_yolo_provenance(
    config, source_path=video_path, timestamp_basis="nominal_fps",
)
detector = DetectionService(YOLODetector(config))
persistence = DetectionPersistenceService(SessionLocal, max_batch_size=128)
try:
    with persistence.managed_run(video_id, provenance) as run_id:
        # FrameInput objects and decoding remain caller responsibilities.
        batch = []
        for frame in decoded_frames:
            batch.append(detector.detect(frame))
            if len(batch) == persistence.max_batch_size:
                persistence.save_results(run_id, batch)
                batch.clear()
        if batch:
            persistence.save_results(run_id, batch)
    summary = persistence.get_summary(run_id)
finally:
    detector.close()
```

This is an API example, not a runnable video pipeline or a new GUI action.
For cooperative cancellation raise DetectionRunCancelled inside managed_run;
outside it call cancel_run explicitly. Do not discard/reclassify persisted raw
predictions as approved labels.

## Verification and local acceptance (2026-12-21)

- User-reported Windows regression for 6.3.2: **357 passed in 36.08 s**.
- Review database: isolated UTF-8 PostgreSQL 16.2. Applied existing migrations;
  Alembic check reported no new upgrade operations (head 30b6c3d00101).
- New provenance and service suite: **44 passed in 3.61 s** (8 offline
  provenance tests, 35 deterministic service/integration tests and one
  opt-in genuine YOLO persistence test).
- Complete review suite: **401 passed in 5.78 s** with genuine YOLO11n CPU
  checkpoint and sample enabled.
- New real test generated a one-frame video from the upstream sample,
  decoded the frame, ran actual YOLO inference, persisted its result and
  reconstructed the identical DetectionResult and file hashes.
- Tested state validation, committed visibility, aggregate progress including
  empty frames, database child CHECK failure and whole-batch rollback,
  prior-batch durability, managed success/failure/cancellation, failure of
  terminal write, provenance, duplicate concurrent writers and concurrent
  completion versus a write. These two-thread functional tests are not
  production throughput benchmarks.

No new package, database migration, Docker change or requirements file.
Run with PostgreSQL and existing .venv configured, against a dedicated
development/test database (not valuable research data). The service tests
must verify real commits, so they create uniquely named temporary projects,
videos and runs and delete only their own project in fixture cleanup.
If forcibly interrupted, test-only projects named "UBAAS 6.3.3 test ..."
may remain. Do not run these tests on a production database.

```powershell
python -m alembic current
python -m alembic check
python -m pytest tests/test_detection_provenance.py tests/test_detection_persistence_service.py -q
python -m pytest tests/ -q
```

With the same real-checkpoint opt-in as Phase 6.3.2, expect 44 new passes
and 401 full passes. Without UBAAS_YOLO_WEIGHTS, the new real test and two
existing real tests skip (43 new passed/1 skipped, 398 full passed/3 skipped).
The checkpoint and sample are not included in the patch. Refer to
YOLO_INTEGRATION_TESTING.md for existing environment settings.

Windows regression for this phase, GPU, actual VFR PTS, real research videos,
large-scale throughput and abrupt-crash recovery are not verified.

Next: **6.3.4 — Video Detection Pipeline**: connect source decoding, bounded
inference batches, progress/cancellation and this persistence service over a
video, with explicit timestamp/frame-selection policy.

## Phase 6.3.4 integration update

VideoDetectionPipeline now uses this service for short bounded transactions
around sequential decoding and inference, with source hash, selection policy,
committed progress and cooperative cancellation. See
[Video detection pipeline](VIDEO_DETECTION_PIPELINE.md). The previous Windows
acceptance was confirmed by the user: 401 passed in 73.23 s.
