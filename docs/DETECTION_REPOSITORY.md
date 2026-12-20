# Phase 6.3.2 — Detection Repository

## Purpose

The repository bridges the immutable detector domain result and the PostgreSQL
schema introduced in Phase 6.3.1. It is intentionally not an inference service,
tracker, identity assignment tool, or approved annotation store.

    DetectionResult
        -> DetectionRepository.save_result(run_id, result)
        -> detection_frames + detections (one atomic savepoint)
        -> DetectionRepository.get_result(run_id, frame_index)
        -> DetectionResult

## Public API

Import from `src.database.repositories`.

| Operation | Return value / behavior |
| --- | --- |
| `create_run(video_id=..., backend=..., model_name=..., model_version=..., configuration=..., environment=..., timestamp_basis=..., weights_sha256=None, source_sha256=None)` | New pending DetectionRun; caller commits |
| `get_run(run_id)` | DetectionRun or None |
| `list_runs(video_id)` | Runs ordered by ascending ID for one video |
| `save_result(run_id, result)` | DetectionFrame with ordered DetectionRecord rows, even if empty |
| `get_frame(run_id, frame_index)` | Frame plus eager-loaded run and detections, or None |
| `get_result(run_id, frame_index)` | Reconstructed domain DetectionResult or None |
| `list_frames(run_id, ...)` | Frames ordered by source frame index |
| `list_detections(run_id, ...)` | Raw observations ordered by frame index, then detection index; frame loaded |

Both paged methods support optional inclusive `start_frame`, `end_frame`,
`start_time`, `end_time`, `limit` (default 100, positive), and `offset`
(default 0, nonnegative). Filters are combined using AND. Detection retrieval
also supports `class_id` and inclusive `min_confidence` (0–1).
Missing run IDs return empty lists for queries; missing valid frame keys return
None. IDs are positive integers; frame indices and times start at zero.
Returned ORM entities belong to the supplied session, so normal SQLAlchemy
expiration/refresh rules apply after external changes. Pagination is over the
current query results, not a snapshot of a changing run.

## Transaction contract

The caller supplies and owns a SQLAlchemy Session. create_run and save_result
flush inside nested transactions (PostgreSQL SAVEPOINT), never commit or roll
back the outer transaction. A successful write is durable only after the caller
commits. A failed child insert rolls back that frame and all of its detections
without rolling back prior successful caller work. SQLAlchemy flushes already
pending caller changes before entering a savepoint; callers must provide a
usable session without unrelated invalid pending changes.

A SELECT FOR UPDATE on the parent run serializes writers using this
repository. Locks acquired by successful writes last until the outer
transaction ends; keep transaction batches bounded. The database unique
constraint (run_id, frame_index) protects against repeated frames, including
writers bypassing the repository lock. A duplicate raises
DuplicateDetectionFrameError; it never replaces or merges an existing frame.
No repository update or delete API is introduced for raw results. Concurrent
production throughput and locking behavior under load have not yet been
benchmarked. Run lifecycle transitions belong to the persistence service.

## Invariants

- The video must exist. Metadata fields are validated against storage lengths,
  optional hashes are lowercase SHA-256 digests (the repository does not read
  or hash files), and configuration/environment snapshots must be JSON objects.
- Only pending/running runs accept writes. Completed, failed and cancelled
  runs reject appends. Result model name must match the run.
- Domain values and nested bounding boxes are validated again at the database
  boundary. Boxes must be finite, nonnegative, nonempty, and within the
  actual result frame dimensions. Known imported video width/height must
  agree with the result dimensions; missing metadata is allowed. No scaling
  or clipping is done. A source with rotated/variable dimensions requires
  explicit handling in the later pipeline before saving.
- For nominal_fps, video FPS must be finite and positive; timestamp must match
  frame_index / FPS within one microsecond (absolute tolerance). For pts and
  provided, original nonnegative finite timestamps are preserved rather than
  fabricated or converted. The repository does not verify decoded PTS,
  source duration or frame count; these may be unknown/approximate metadata.
- Every successfully processed frame is recorded, including zero detections.
  An empty result differs from a missing/unprocessed frame.
- Detection order, confidence, class ID/label, floating-point XYXY coordinates,
  source frame index, timestamp, and processing time are retained.
- Model runs remain independent. No Track ID or Subject ID is created and no raw
  observation becomes researcher-approved ground truth.

Validation failures raise DetectionRepositoryError, a ValueError subclass;
missing write run raises DetectionRunNotFoundError; duplicate writes raise
DuplicateDetectionFrameError. Unexpected database exceptions propagate rather
than being silently swallowed.

## Example (caller owns the transaction)

```python
from src.database.connection import SessionLocal
from src.database.repositories import DetectionRepository

# video_id and detector_result must refer to the same imported video.
# Use the actual model/version and actual runtime configuration/environment.
with SessionLocal.begin() as session:
    repository = DetectionRepository(session)
    run = repository.create_run(
        video_id=video_id,
        backend="ultralytics",
        model_name=detector_result.model_name,
        model_version=actual_model_version,
        configuration=actual_configuration,
        environment=actual_environment,
        timestamp_basis="nominal_fps",
        weights_sha256=actual_weights_hash,
    )
    repository.save_result(run.id, detector_result)
    restored = repository.get_result(run.id, detector_result.frame_index)
    assert restored == detector_result
    run_id = run.id
# Context manager commits on success and rolls back on error.
```

This example demonstrates the repository contract; the caller must supply the
variables. The later persistence service will construct these run metadata
values and manage lifecycle. Do not mix outputs from different model versions
in one run even if they have the same model name.

## Acceptance

No change to the database schema, Alembic revision, Docker or requirements.
Keep the existing single requirements.txt and use the database already
migrated in Phase 6.3.1. With PostgreSQL running and the development/test
database URL configured, execute from the project root:

```powershell
python -m alembic current
python -m alembic check
python -m pytest tests/test_detection_repository.py -q
python -m pytest tests/ -q
```

Expected head: 30b6c3d00101. If the preceding migration has not yet been
applied, back up important data and run the previous phase's upgrade first.
Do not generate a new migration for this repository. Test against a dedicated
development/test database, not valuable research data. Test fixtures roll back
their writes, including the deliberate child CHECK failure.

## Verification (2026-12-20)

- User-reported Windows regression for 6.3.1: **305 passed in 29.12 s**.
- Review database: isolated PostgreSQL 16.2 (UTF-8), both existing Alembic
  migrations applied; Alembic check: no new upgrade operations.
- New PostgreSQL repository tests: **52 passed in 1.84 s**.
- Complete review suite: **357 passed in 8.64 s**, including existing genuine
  YOLO11n CPU checkpoint/sample opt-in tests.
- No new runtime requirement. Temporary review PostgreSQL binaries and public
  checkpoint/sample are not distributed in the patch.
- Tested successful round trips, zero detections, separate runs, duplicate and
  terminal-run rejection, metadata validation, bounding-box and numeric
  checks, timestamp policies, filtered/paged retrieval, real database CHECK
  failure rollback, and caller-owned transaction visibility/rollback.
- GPU acceleration, user Windows/database regression for this phase, VFR PTS
  reconstruction, and large multi-writer workloads remain unverified.

Next: **6.3.3 — Detection Persistence Service**: run lifecycle, provenance
capture, explicit transaction boundaries and orchestration. Video inference
pipeline and evaluation remain subsequent phases.

## Phase 6.3.3 integration update

The service layer now owns production-orchestration transactions, run lifecycle
and bounded batches. The repository retains its caller-owned transaction and
pending/running compatibility contract; new lock_run and get_run_statistics
operations support serialized transitions and consistent progress summaries.
See [Detection persistence service](DETECTION_PERSISTENCE_SERVICE.md). The
Phase 6.3.2 Windows regression was confirmed by the user: 357 passed in 36.08 s.
