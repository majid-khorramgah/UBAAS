# Phase 7.5 — BoT-SORT Integration

## Scope and algorithm choice

UBAAS now supports two concrete MOT algorithms: ByteTrack and BoT-SORT.
The latter adapter uses the genuine Ultralytics BOTSORT implementation
(with its XYWH Kalman state and optional global camera-motion compensation).
It consumes existing UBAAS detector evidence rather than running YOLO again.
Both adapters use TrackerInterface, TrackingService, the original tracking
domain contracts and the same session-scoped ID/evidence checks.

References: [Ultralytics tracking guide](https://docs.ultralytics.com/modes/track/),
[BoT-SORT API](https://docs.ultralytics.com/reference/trackers/bot_sort/), and
[GMC API](https://docs.ultralytics.com/reference/trackers/utils/gmc/).

BoT-SORT is implemented here with **appearance Re-ID disabled**. The project
research requirements in README Section 31 do not require identifying people
across recordings for observation counts. Appearance embeddings, Re-ID
evaluation and researcher-approved identity matching belong to Phase 9;
the adapter deliberately rejects with_reid=True rather than silently ignoring
it or loading a model. No face recognition, appearance model, tracking model
download or research Subject ID assignment is introduced.

| Adapter | Tracker name | Required source images | Key distinction |
| --- | --- | --- | --- |
| ByteTrackTracker | bytetrack | No | Existing geometry/score association |
| BoTSortTracker (default) | botsort | Yes, for every actual frame | BoT-SORT XYWH motion model plus sparse optical-flow GMC |
| BoTSortTracker (fixed-camera mode) | botsort | No | BoT-SORT without GMC or appearance embeddings |

These are alternative independent tracker sessions; neither algorithm is
assumed more accurate without evaluation on appropriate data. Phase 8
will compare tracking performance and tune parameters. The GUI selector
belongs to the later GUI integration phase.

## Configuration

Import BoTSortConfig, BoTSortTracker and create_tracker from src.tracking.

BoTSortConfig shares the validated association fields with ByteTrackConfig
but is a distinct immutable configuration type to prevent accidental
algorithm/configuration mismatches.

| Setting | Default | Description |
| --- | ---: | --- |
| track_high_thresh | 0.25 | High-score association threshold |
| track_low_thresh | 0.10 | Lower cutoff of the second association stage |
| new_track_thresh | 0.25 | New track admission threshold |
| track_buffer | 30 | Lost-track retention in backend updates |
| match_thresh | 0.80 | Association cost threshold |
| fuse_score | True | Include detection score in association |
| class_id | 0 | One detector class per execution; COCO person by default |
| gmc_method | sparseOptFlow | Camera-motion compensation |
| with_reid | False | Reserved; enabling appearance Re-ID is rejected until Phase 9 |

The supported GMC choices in Phase 7.5 are exactly sparseOptFlow and none.
Additional upstream methods such as ORB, SIFT and ECC are not exposed here
until compatibility and comparative validation are undertaken. This is a
deliberate restricted integration, not a claim that the upstream algorithm
has no other modes. Internal proximity and appearance thresholds use the
backend's ordinary configuration values but have no active appearance role
with Re-ID disabled.

The existing YOLO default is unchanged. For low-confidence association,
if using the default tracker low threshold 0.10, explicitly set a detector
threshold of 0.10 or below when appropriate and record that run setting.
No evidence can be recovered after the detector discarded it.

## Explicit tracker selection

```python
from src.tracking import (
    BoTSortConfig, ByteTrackConfig, TrackingService, create_tracker,
)

# Select one fresh adapter at the beginning of each independent run.
tracker = create_tracker("botsort", BoTSortConfig(gmc_method="none"))
with TrackingService(tracker) as service:
    for output in service.iter_results(ordered_detection_results):
        print(output.tracker_name, output.tracking_session_id, output.frame_index)

# Existing alternative:
tracker = create_tracker("bytetrack", ByteTrackConfig())
with TrackingService(tracker) as service:
    for output in service.iter_results(ordered_detection_results):
        print(output.tracker_name, output.tracking_session_id, output.frame_index)
```

These examples assume a re-iterable sequence or fresh iterable for each run.
The factory accepts only the canonical names bytetrack and botsort; it
does not silently substitute another algorithm or ignore the supplied
configuration. Direct ByteTrackTracker and BoTSortTracker construction
remain supported. Switching algorithm/configuration starts a new service
and tracker session; never join IDs between runs.

## Using GMC with matching source frames

Default BoTSORT requires the actual matching original FrameInput for every
processed frame, including a real empty detection result. For a service with
an existing DetectionService, process_frame/iter_results(FrameInput) already
forwards the matching image. For precomputed detections pass it explicitly:

```python
from src.tracking import BoTSortTracker, TrackingService

with TrackingService(BoTSortTracker()) as service:
    for detected, original_frame in ordered_detection_frame_pairs:
        tracked = service.update(detected, frame=original_frame)
```

The existing interface validates matching frame index, timestamp and
dimensions before invoking the adapter. Missing pixels raise
MissingTrackingImageError without entering the backend. GMC requires uint8
source pixels with height and width at least 2; 2D grayscale, 1-channel
grayscale and BGRA images are converted to private BGR working buffers.
Three-channel arrays are interpreted as BGR and copied contiguously.
No resizing, colour-scale guessing or mutation of caller pixels occurs.
Adapter-level unsupported pixel formats fail closed under the normal
reset-required error guard. In none mode, no source pixels are forwarded
to the backend even if a FrameInput is supplied.

GMC estimates image-coordinate camera motion using the actual upstream
sparse optical flow path. On insufficient texture, large scene changes or
other motion-estimation failures, the upstream backend may use an identity
warp. This adapter does not report a calibrated camera transform or
independent motion quality/confidence measurement. For fixed cameras or
precomputed detections without images, explicitly use gmc_method="none".
For normal tracking use frame_step=1. A fixed sampling stride means one
backend update per selected image and does not recreate omitted frames.

## Evidence, lifecycle and compatibility

ByteTrack and BoT-SORT now share private Ultralytics MOT compatibility
and evidence conversion helpers, extracting the previously tested
implementation rather than duplicating ordinal/ID handling. Public
ByteTrack construction, config, errors and tracking behavior are retained.
Shared logic handles:
- independent candidate ID allocation, including older globally counted
  backend versions; no global package edits;
- filtered-candidate ordinals through high/low-score subsets and mapping
  back to the original DetectionResult;
- validated finite XYXY, clipping to frame bounds, exact original detector
  class/name/score, rejection of duplicate/conflicting associations,
  and missing independent tracking confidence represented by None;
- older constructors with frame_rate and newer constructors without it;
  retention buffer remains backend updates, original timestamps unchanged.

Both adapters emit confirmed detection-associated results only. Internal
tracking may lose, age, remove and reactivate objects; explicit lost,
removed, unobserved and predicted domain rows remain Phase 7.6. Real empty
frames still advance the BoT-SORT backend and, when enabled, its camera
motion history. Reset starts a new session and clears tracker state AND
upstream GMC previous frame/keypoints; close releases adapter ownership of
the backend and the camera-history state. A separate detector remains
caller-owned. Neither adapter keeps a service-level image history, and
appearance extraction is disabled. User-governed data access and retention
remain required; avoid unnecessary source-image processing or cross-video
identity relationships.

## Requirements and testing

No new dependency, model weights, schema or migration change is needed.
Phase 7.4 requirements already include Ultralytics, OpenCV, NumPy, lap and
packaging. Keep the existing single requirements file.

```powershell
python -m pytest tests/test_botsort_config.py tests/test_botsort_tracker.py -q
python -m pytest tests/ -q
```

97 new tests require no YOLO weights and cover validated configuration and
algorithm selection, independent tracker sessions (including cross-algorithm
reset), actual camera-motion estimation on a deterministic translated
textured frame, optional source image requirements, grayscale/BGRA/strided
buffer handling, original ordinal and score preservation, genuine empty
updates, recovery, reset of camera history, malformed backend output,
typed failures and close. One optional new test connects genuine YOLO
inference to genuine BoT-SORT with actual matching images, reusing the
existing UBAAS_YOLO_WEIGHTS/UBAAS_YOLO_SAMPLE_IMAGE opt-in. The repeated-frame
test verifies integration, not field performance on natural footage.

Version coverage: older Ultralytics 8.3.0 and 8.3.200 plus 8.4.251 checked,
not every possible package release. No claim of scientific MOT accuracy,
behaviour-model validity, health inference, validated MOHAWk coding,
real-world camera motion robustness or field generalisation is made.

### Actual verification (2026-12-21)

| Environment | Result |
| --- | --- |
| Ultralytics 8.4.251; new BoT-SORT suites, actual YOLO CPU opt-in | 98 passed in 9.44 s |
| Ultralytics 8.3.0; combined ByteTrack/BoT-SORT suites, no YOLO opt-in | 199 passed, 2 skipped in 4.71 s |
| Ultralytics 8.3.200; combined suites, no YOLO opt-in | 199 passed, 2 skipped in 3.33 s |

Final full review suite: **1015 passed, 1 warning in 41.64 s** on
disposable PostgreSQL 16.2 UTF-8 with genuine YOLO11n CPU opt-in. The
existing anyio pytest-plugin deprecation warning is not a test failure.
Alembic check: no new upgrade operations detected.
Previous user-reported Windows regression: 917 passed in 30.68 s.
New phase Windows acceptance remains pending. With the optional YOLO
checkpoint unset, seven genuine-YOLO tests across the project are expected
to skip (1008 non-opt-in tests); the synthetic actual MOT/GMC tests run.

Next: **7.6 — Track Lifecycle and Empty-Frame Handling**.


## Phase 7.6 Lifecycle Update

Both MOT adapters support opt-in lifecycle output through
`emit_lifecycle=True` in their respective configuration.

Existing confirmed-only behaviour remains the default.
See [Track Lifecycle](TRACK_LIFECYCLE.md) for state semantics,
transition evidence, reset behaviour and verification commands.
