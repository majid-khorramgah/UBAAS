# Phase 6.3.4 — Video Detection Pipeline

## Purpose

This phase connects the existing video playback engine, detector interface,
run provenance and transactional persistence service. It exposes a synchronous
model-independent Python API and an explicit database-writing YOLO CLI for an
already imported video. It does not modify, cut, copy or annotate the source
video, save extracted image files, create identities or approve detections.

    Registered Video ID -> Video.file_path (read only)
                      -> VideoPlaybackEngine (sequential decoding)
                      -> FrameInput (original index + nominal timestamp)
                      -> DetectionService (model-independent)
                      -> bounded DetectionResult batch
                      -> DetectionPersistenceService (transactions and lifecycle)
                      -> PostgreSQL
                      -> committed progress + summary

## Frame selection and timestamps

`VideoDetectionOptions` uses zero-based source indices:

| Option | Default | Meaning |
| --- | --- | --- |
| start_frame | 0 | Inclusive source index |
| end_frame | None | Exclusive source index; None uses decoder-reported frame count |
| frame_step | 1 | Relative stride from start_frame |
| max_frames | None | Maximum selected frames to infer, not decoded count |
| batch_size | 32 | Maximum results per commit (service limit defaults to 128) |

Example: start_frame=1, end_frame=8, frame_step=3 selects source indices
1, 4, 7. Adding max_frames=2 selects 1, 4. No silent clipping of invalid
ranges. Selection is a lazy range, not a list of all indices.

The playback engine decodes sequentially from index zero through the last
selected frame. This avoids inaccurate random seeking into compressed video.
Skipped frames are decoded but never inferred or stored. Starting near the
end of a long video therefore still requires sequential decoding of earlier
frames. The pipeline stops at the last selected frame, not at trailing
unselected frames. The decoder-reported source frame count can be approximate;
unexpected EOF before the last selected frame, index discontinuities and
decoded dimension changes fail the run.

For each selected frame, timestamp_seconds is frame_index / imported nominal
FPS (which must be finite and positive and agree with decoder FPS within
1e-6 absolute/relative tolerance). The persistence repository verifies these
timestamps. The run is explicitly marked nominal_fps; this is NOT verified
presentation timestamp (PTS) reconstruction for variable-frame-rate footage.
Do not interpret it as exact VFR timing. pts and provided timestamp modes
remain available in the lower-level repository/service but are intentionally
not accepted by this OpenCV-only pipeline.

## Source and provenance

The pipeline loads the path from the registered Video ID rather than taking an
independent video path. The source must exist. If registered size and/or
dimensions are present they must agree with the source/decoder. FPS must
always be known. Incorrect metadata requires inspection/re-import; the
pipeline does not silently alter metadata or resize frames.

The pipeline hashes the actual source file before inference, compares any
supplied source SHA-256, and records the actual digest in the run. A size,
modification-time and file identity fingerprint is checked around hashing,
before processing and before successful completion to detect ordinary source
changes. This is best effort, not a cryptographic guarantee that a file cannot
change during inference. Keep imported source and checkpoint files immutable
during execution; do not edit the database video metadata or run through a
separate writer while the pipeline is active. The YOLO helper records trusted
local checkpoint hash/config and installed versions; a generic caller must
provide accurate model/version metadata.

The existing JSONB configuration is extended with a reserved video_pipeline
object: requested options, reported decoder frame count/dimensions/FPS,
canonical nominal FPS, selection policy, planned frame count and last
selected index. The original metadata dict is not mutated. A distinct run ID
is created per execution; raw observations do not become labels or subjects.

## Python API

```python
from src.database.connection import SessionLocal
from src.detection import YOLODetectorConfig
from src.services import VideoDetectionOptions, VideoDetectionPipeline

# video_id must be the ID of an existing imported test/development video.
# weights_path must identify the actual trusted local YOLO checkpoint.
pipeline = VideoDetectionPipeline(SessionLocal)
report = pipeline.run_yolo(
    video_id,
    YOLODetectorConfig(model_path=weights_path, device="cpu"),
    VideoDetectionOptions(max_frames=30, frame_step=2, batch_size=8),
    on_progress=lambda p: print(p.run_id, p.committed_frames, p.planned_frames),
)
print(report.summary)
```

For another DetectorInterface backend, wrap it in DetectionService then call
pipeline.run(video_id, detector_service, provenance, options, ...). The caller
owns that detector service and closes it; run_yolo owns and closes its
internally created detector. The pipeline releases its playback engine on
success or failure. No transaction is held during hashing or model inference.
Only one decoded image plus a bounded result batch is needed; no frame arrays
are loaded for the whole video.

on_progress receives an initial zero-commit snapshot and one snapshot after
each successful batch commit. It contains run ID, planned selected frame
count, number of decoded frames so far (including skipped frames), committed
selected frame count, cumulative raw detection count, last committed source
index and a fraction of selected frames committed. Counts are not unique
people. A 100% committed fraction is not itself proof that finalization has
succeeded; inspect terminal run status. The report returns the persisted
summary, progress, decoder-reported frame count and nominal FPS on success.

Supply should_cancel (e.g. threading.Event.is_set) for cooperative cancellation.
It is polled before/after preflight, before each decode, after each inference,
before each batch commit and before finalization. Cancellation is not
instantaneous while hashing, decoding, inference or a database commit is
blocking. Preflight cancellation/errors create no run. Cancellation after
run creation is propagated as DetectionRunCancelled (or KeyboardInterrupt)
and the managed run is cancelled. Uncommitted results in the current batch
are discarded. Previously committed batches remain durable; unexpected
errors mark failed, propagate and include the run ID in an exception note
when available. A callback error also fails the run; callbacks must be fast
and should not throw. Finalization failure can leave uncertain database
state: inspect persistent status, do not assume completion. Abrupt process
termination recovery/resume is not implemented. See
DETECTION_PERSISTENCE_SERVICE.md.

This is synchronous backend orchestration. Future PySide6 integration must
run it off the main GUI thread and forward progress/cancellation safely.
No new GUI button/background worker is added in this phase.

## CLI (optional manual test)

From the repository root with .venv and the development/test database active:

```powershell
python -m scripts.run_video_detection --help
```

The following example deliberately writes a new detection run. Replace the
video ID and checkpoint with values for your already imported test video and
actual local weights before executing (do not use an arbitrary research ID):

```powershell
$videoId = 1
$weights = "models/yolo/yolo11n.pt"
python -m scripts.run_video_detection --video-id $videoId --weights $weights --device cpu --max-frames 30 --frame-step 2 --batch-size 8
```

By default the CLI processes every decoder-reported frame; use --max-frames
for a small smoke run first. --end-frame is exclusive. --confidence sets the
YOLO threshold; the existing YOLO configuration defaults to the COCO person
class. The caller must select appropriate weights/classes for research.
Progress goes to stderr, final JSON summary to stdout. Exit code 0 indicates
successful completion, 1 indicates an error, 130 indicates cancellation.
Ctrl+C cooperatively cancels when caught after a run starts. Re-running the CLI
creates a new run, not an overwrite or automatic resume.

## Acceptance and verification (2026-12-21)

No new runtime dependency, requirements file, Docker change or migration.
Use the same migrated development/test PostgreSQL database and virtual
environment from Phase 6.3.3:

```powershell
python -m alembic current
python -m alembic check
python -m pytest tests/test_video_detection_pipeline.py -q
python -m pytest tests/ -q
python -m scripts.run_video_detection --help
```

- Prior Windows full suite confirmed by user: **401 passed in 73.23 s**.
- Review: disposable PostgreSQL 16.2 (UTF-8); applied existing migrations,
  head 30b6c3d00101; Alembic check found no new upgrade operations.
- New pipeline suite: **43 passed in 4.51 s** (42 deterministic tests and
  one opt-in real checkpoint integration test).
- Complete review suite: **444 passed in 7.15 s** with genuine YOLO11n CPU
  checkpoint and sample opt-in. The real test generated a five-frame AVI,
  selected source indices 0, 2, 4 with nominal times 0, 0.2, 0.4 seconds,
  ran actual YOLO on those frames, committed two batches and reconstructed
  the raw results and file hashes from PostgreSQL.
- Tested complete and bounded/sampled selection, original frame pixels and
  indices, progress visible from an independent database session,
  zero-detection frames, repeat-run independence, preflight errors,
  cancellation before/after commit, inference/database/callback errors,
  premature EOF/index/dimension mismatch and source mutation, ownership
  of detector resources, and CLI dispatch/JSON/error paths.
- CLI real-model inference is exercised through the underlying real pipeline
  test; CLI success/error/JSON routing is deterministic-tested separately.
  GPU, variable-rate PTS, long-video throughput, crash recovery, production
  research database and this phase on user Windows remain unverified.

Tests create unique committed temporary projects, videos and runs and clean
them through project-specific cascade deletion; use a development/test
database. Abrupt test termination can leave test projects named
"UBAAS 6.3.4 test ...". Temporary generated videos, review weights and sample
are not in the ZIP. With existing real-model opt-in enabled, expected counts
are 43 and 444. Without UBAAS_YOLO_WEIGHTS, the new real test and three existing
real tests skip (42 passed/1 skipped in this phase, 440 passed/4 skipped full).
See YOLO_INTEGRATION_TESTING.md for existing opt-in settings.

Next: **6.3.5 — Detection Evaluation**: define reproducible matching and
metrics against researcher-validated reference data, not raw predictions.

## Phase 6.3.5 evaluation integration update

Completed runs with source hashes can be evaluated against independently
reviewed, exhaustive reference JSON via DetectionEvaluationService.
See [Detection evaluation](DETECTION_EVALUATION.md). Prior Windows
acceptance for the video pipeline was confirmed: 444 passed in 55.15 s.
