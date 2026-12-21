# Phase 7.3 — Tracking Service

## Purpose and boundaries

TrackingService connects the existing model-independent DetectionService,
TrackerInterface and per-frame tracking contracts into one chronological
execution. It consumes actual detector evidence, optionally running detection
on caller-provided source images, and publishes validated tracking results
one at a time.

```text
Raw FrameInput -> sequence preflight -> DetectionService.detect
                                         -> DetectionResult + original FrameInput
Existing DetectionResult or TrackingInput -> normalization
               -> TrackingService sequence preflight
               -> TrackerInterface.update -> concrete tracker adapter
               -> validated TrackingResult + TrackingProgress snapshot
               -> future persistence, trajectory and researcher review
```

This service is synchronous, single-worker, and independent of a particular
tracking algorithm or database. It does not decode video, launch background
jobs, write tracks/trajectories, evaluate identity continuity or assign
researcher identities. Phase 7.4 will implement ByteTrack; subsequent phases
add BoT-SORT, persistence and research tools. Software tests do not establish
tracking accuracy.

## Public API

Import TrackingService and TrackingProgress from src.tracking.

| API | Contract |
| --- | --- |
| TrackingService(tracker, *, detector=None, frame_step=1) | Adopt an initialized TrackerInterface after successful reset; optionally borrow open DetectionService |
| update(detection_result, *, frame=None) | Accept DetectionResult or TrackingInput and optional matching image; return TrackingResult |
| process_frame(frame) | Use borrowed DetectionService to detect a FrameInput, then update tracker; return TrackingResult |
| iter_results(inputs) | Lazy iterable of FrameInput, DetectionResult or TrackingInput; yield one TrackingResult per successful input |
| progress | Immutable snapshot of successful updates |
| tracking_session_id | Active progress/session namespace from the underlying tracker |
| frame_step | Fixed positive source-frame stride for this service |
| needs_reset / is_closed | Lifecycle state |
| reset() | Clear backend, rotate session and clear progress only after success |
| close() | Terminal, idempotent close of owned tracker; never close borrowed detector |
| context manager | Close on exit; preserve body exception if ordinary cleanup also fails |

Construction performs a reset even for a newly constructed tracker. This
prevents adoption of previous unknown backend state. Initialization failure
leaves ownership with the caller; a failed reset may leave the supplied tracker
requiring reset. Once adoption succeeds, the service exclusively owns the tracker
and all of its mutations, including cleanup. Do not separately call the tracker's
update/reset/close hooks while the service owns it. A token change from an external
reset is detected; an external update with the same token cannot generally be
detected. This class uses a reentrancy guard but is not thread-safe.

Detector ownership is separate. The supplied DetectionService remains caller-owned;
closing a tracking service never closes it. A missing or closed detector prevents
process_frame but not use of existing detection results. Detector failures
propagate as the original detection error and do not advance the tracker or
progress. The detector is expected to be frame-independent; the service cannot
roll back its own internal side effects.

## Sequence contract

- One logical source video, detector configuration and coordinate system per
  session. The caller must enforce source identity and model configuration or
  weights; the service checks model name and image dimensions, not source hashes,
  video IDs or checkpoint identity.
- First source frame may have any valid nonnegative index. Default frame_step=1
  requires every ensuing source frame exactly once, in chronological order.
- Explicit positive integer frame_step permits fixed sampled sequences. Next
  frame must equal last successful frame plus frame_step. Frame indices remain
  original (not renumbered), and timestamps are preserved rather than recomputed.
  Sampling is not equivalent to processing every frame: motion/age parameters
  of future adapters must account for the effective sampling rate. Use step 1
  for normal tracking unless the adapter documents sampling support.
- Original timestamps in seconds must strictly increase; variable spacing is
  allowed. Timestamp validation does not infer a nominal FPS or require a
  zero timestamp on a nonzero first frame. Equal rounded timestamps are rejected;
  input must retain adequate original timestamp precision.
- Frame width, height and detector model name must stay unchanged. These are
  bound by the first successful result. Tracking domain limits are checked
  before backend invocation.
- A genuinely empty DetectionResult is an actual processed frame and is always
  passed to the tracker, including when a matching image is required. Missing
  frames are not fabricated as empty results.
- Duplicate, reverse, irregular/skipped steps, non-increasing timestamps or
  changed dimensions/model are TrackingSequenceError. No tracker update or
  progress change occurs. With process_frame, check ordering and metadata before
  detector inference too. Invalid input is InvalidTrackingInputError.
- Seek, change video, change model/configuration or restart: reset successfully
  or create a new service. Do not join tracks across session IDs, and do not
  treat algorithm IDs as database Track IDs or Subject IDs.

## Execution and progress

```python
from src.tracking import TrackingService

# tracker: initialized TrackerInterface (future ByteTrack/BoT-SORT adapter)
# detector: existing open DetectionService
# source_frames: caller's iterable of ordered FrameInput
with TrackingService(tracker, detector=detector) as service:
    for tracked in service.iter_results(source_frames):
        snapshot = service.progress
        print(tracked.frame_index, snapshot.processed_frames)
        # Deliver result to a future consumer; no persistence here.
# Caller closes the detector at its own lifecycle boundary.
```

For precomputed detector evidence use a detection-only adapter or provide
the matching original frame:

```python
with TrackingService(tracker) as service:
    output = service.update(detection_result, frame=original_frame)
```

These examples assume distinct initialized tracker instances per example.
To retain exact detector evidence alongside tracking results for future
storage, call the DetectionService explicitly and pass that exact result to
update rather than using the raw-frame convenience method. Pixel arrays
remain caller-owned. TrackingService does not accumulate a history of frames,
results, unique track IDs or detection inputs; backend storage is separate.
iter_results reads lazily, stops at the first exception, and does not retry,
reset or close the service automatically. Stop consuming between results
for cooperative cancellation; an in-progress synchronous inference cannot
be interrupted through this API. A paused iterator rejects reset or a
different successful update between yields, including mutations by a source
iterable. A new iterator can start at the expected next frame.

TrackingProgress is a frozen dataclass. It records the active session token,
frame_step, number of successful processed frames, first/last frame index,
last timestamp, dimensions, detector name, total input/matched/unmatched
detections, total observations, predicted and unobserved observations, and
the expected next frame index (None before the first successful result).
Counts are frame-wise cumulative observations, not unique pedestrians,
database commits or approved annotations. Snapshots held by callers do not
change when the service updates or resets. The service has no total frame
count and does not invent a completion percentage.

## Error and lifecycle policy

| Event | Consequence |
| --- | --- |
| Input/sequence/required-image preflight failure | No tracker advancement; successful prefix intact; correct input and retry expected frame |
| Detector error or invalid detector result | No tracker update; original detection error propagated |
| Backend update error, interruption or invalid tracking result | Tracker flags reset-required; progress remains last successful snapshot |
| Failure publishing a successful tracker result | Service flags reset-required; do not retry an uncertain update |
| Successful reset | Independent new token, zero counters, unbound source metadata, same stride |
| Failed reset | Old snapshot/token retained; updates blocked |
| Reentrant mutation | TrackerStateError; no recursive operation |
| External reset | Service refuses processing until service.reset succeeds |
| Closing service | Owned tracker closed at most once; borrowed detector untouched |
| Cleanup error | Service stays closed; error propagates, or original context body error retains cleanup note |

No transparent retry, implicit reset or fictional rollback follows a failed
stateful backend update. For a failed sequence, earlier results are valid
proposals scoped to their original execution token, not automatically persisted
or approved. Full tracking lifecycle transitions and ID stability are the
responsibility of the concrete adapter and future evaluation.

## Verification

Run the new suite, then the entire project:

```powershell
python -m pytest tests/test_tracking_service.py -q
python -m pytest tests/ -q
```

86 new offline tests use deterministic fake adapters and cover the
sequence, metadata, input, progress, empty frames, stride, reset,
error, iterator and resource contracts. One additional opt-in test
connects actual YOLO frame inference to a contract-only tracker double,
using the existing UBAAS_YOLO_WEIGHTS and UBAAS_YOLO_SAMPLE_IMAGE settings.
It does not test a real MOT algorithm.

No new package, requirements file, schema or migration changes.

Actual verification (2026-12-21):

- Prior user-reported Windows 7.2 suite: 727 passed in 58.77 s.
- Offline service tests: 86 passed in 0.52 s.
- Service tests with actual YOLO CPU inference: 87 passed in 8.05 s.
- Full final suite: **814 passed, 1 warning in 28.70 s** on PostgreSQL 16.2
  UTF-8 and genuine YOLO11n CPU opt-in. The warning is an installed anyio
  pytest plugin deprecation, not a tracking test failure.
- Existing Alembic migrations applied; no new upgrade operations.
- Without opt-in weights, one new and four prior real-model tests are
  expected to skip. Windows acceptance for this phase remains pending.
- Next: **7.4 — ByteTrack Integration**.

## Phase 7.4 concrete backend update

The service can now adopt ByteTrackTracker(ByteTrackConfig()) as the first
actual MOT algorithm. It remains unchanged and owns the adapter's lifecycle.
For low-confidence recovery align the detector threshold with the ByteTrack
low threshold explicitly; no global detector default changed. See
[ByteTrack](BYTETRACK.md) for executable usage, compatibility and tests.

## Phase 7.5 algorithm selection update

TrackingService can manage either ByteTrackTracker or BoTSortTracker,
created explicitly or by create_tracker. Default BoT-SORT uses matching
images to estimate camera motion, forwarded by process_frame/iter_results
or supplied with a precomputed result. Use an independent session for
each algorithm/configuration. See [BoT-SORT](BOTSORT.md); no GUI selector
or evaluation claim is introduced by this factory.


## Phase 7.6 Lifecycle Update

Both MOT adapters support opt-in lifecycle output through
`emit_lifecycle=True` in their respective configuration.

Existing confirmed-only behaviour remains the default.
See [Track Lifecycle](TRACK_LIFECYCLE.md) for state semantics,
transition evidence, reset behaviour and verification commands.


## Phase 7.7 — Persistence integration

Completed detection runs now support independent raw tracker executions
through TrackingPersistenceService. Lifecycle-enabled TrackingResult
objects can be stored and reconstructed against their exact original
DetectionFrame and DetectionRecord evidence. Algorithm identities are
session local; existing research Track and Subject entities remain
separate. See [Tracking Persistence](TRACKING_PERSISTENCE.md) for
the schema, migration, transaction boundaries, replay API and verification.
