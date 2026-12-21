# Phase 7.4 — ByteTrack Integration

## Scope

UBAAS now has a concrete ByteTrackTracker implementing TrackerInterface.
It uses the actual Ultralytics BYTETracker algorithm (Kalman-filter motion
estimation and two-stage association), not a demonstration tracker or an
independent reimplementation. It consumes existing UBAAS DetectionResult
objects and does not call YOLO again or need source pixels, a tracking
checkpoint, GPU, a database or network access for the tracking update.

```text
DetectionResult (original candidate order and original-frame XYXY)
 -> single-class filtering with original ordinal map
 -> NumPy-backed Ultralytics Boxes + preserved input ordinals
 -> actual BYTETracker association / motion / internal lifecycle
 -> validated confirmed track rows
 -> TrackingResult / TrackObservation using original detector evidence
 -> future lifecycle output, persistence, trajectories and researcher review
```

References for backend contracts and tuning:
- https://docs.ultralytics.com/modes/track/#bytetrack
- https://docs.ultralytics.com/reference/trackers/byte_tracker/
- https://docs.ultralytics.com/reference/trackers/utils/matching/

The application uses the existing Ultralytics package. Its installed version
can be recorded with tracker.backend_version. No tracking weights are
downloaded. Review the dependency's own license/distribution terms when
preparing a software release.

## Installation

The single requirements.txt is updated with lap>=0.5.12,<1 (the linear
assignment solver used by Ultralytics) and packaging>=23 (explicit version
validation utility dependency; normally already installed transitively).
The pre-existing ultralytics>=8.3,<9 requirement remains unchanged.

```powershell
python -m pip install -r requirements.txt
python -c "import ultralytics, lap; print(ultralytics.__version__, lap.__version__)"
```

The adapter lazily imports the tracker backend when constructed and checks
the installed LAP solver version before importing the tracker. If dependencies
cannot be imported or the backend cannot be initialized, a
TrackerInitializationError retains the cause and advises installing project
requirements. No hidden custom dependency installation, model downloads,
database migration, or extra requirements file is introduced by this adapter.

## Configuration

Import ByteTrackConfig and ByteTrackTracker from src.tracking.

| Parameter | Default | Meaning |
| --- | ---: | --- |
| track_high_thresh | 0.25 | High-score association threshold |
| track_low_thresh | 0.10 | Lower cutoff for the second association stage |
| new_track_thresh | 0.25 | New track admission threshold |
| track_buffer | 30 | Backend update units of lost-track retention |
| match_thresh | 0.80 | First-association cost threshold |
| fuse_score | True | Use detector scores when computing association costs |
| class_id | 0 | One detector class per execution; COCO person by default |

Settings are immutable and validated: scores/costs must be finite in [0,1];
low < high; new >= high; match_thresh must be positive; track_buffer is a
positive integer; fuse_score is Boolean; class_id is a nonnegative integer
in the exactly representable backend ID range. Unsupported configurations
raise TrackerConfigurationError.

ByteTrack's association is not a class-aware multiclass classifier. To
prevent arbitrary cross-class associations, this adapter handles exactly
one configured detector class per execution. Nonselected detections remain
unmatched in the original result. Set class_id to the actual pedestrian
class identifier of the detector model (COCO=0). Ensure the caller uses
one model configuration and video source throughout a session.

**Detector confidence matters:** the existing YOLO default confidence
threshold is 0.25. For the default ByteTrack thresholds, use a detector
threshold of 0.10 or lower if you want to supply low-score candidates to the
second association stage. Otherwise the detector discards them before
ByteTrack sees them, reducing potential recovery. The global YOLO default
is deliberately unchanged so previous detection behavior and approved
provenance stay reproducible. Choose and record both configurations for
each experiment, rather than silently changing the detection threshold.

track_buffer counts backend update frames, not seconds. With the older
Ultralytics API, the adapter passes frame_rate=30 solely to preserve this
unit convention. The actual original timestamps/FPS are never rewritten.
Normal tracking should use TrackingService(frame_step=1) and process each
actual source frame, including empty detections. Sampled processing is
supported as one association step per selected input; moving from frame
0 to frame 2 is not equivalent to processing both frames 1 and 2. Choose
the stride and buffer explicitly and validate against research data.

## Public usage

For already-produced detections:

```python
from src.tracking import ByteTrackConfig, ByteTrackTracker, TrackingService

config = ByteTrackConfig(track_buffer=30)
with TrackingService(ByteTrackTracker(config)) as tracking:
    for output in tracking.iter_results(ordered_detection_results):
        for proposal in output.observations:
            print(output.tracking_session_id, proposal.tracker_id,
                  output.frame_index, proposal.detection_index)
```

Example end-to-end inference from a caller-owned iterable of FrameInput
objects and trusted local model weights:

```python
from src.detection import DetectionService, YOLODetector, YOLODetectorConfig
from src.tracking import ByteTrackConfig, ByteTrackTracker, TrackingService

detector = DetectionService(YOLODetector(YOLODetectorConfig(
    model_path="models/yolo/yolo11n.pt",  # replace with your actual local path
    device="cpu",
    confidence_threshold=0.1,
)))
try:
    with TrackingService(ByteTrackTracker(ByteTrackConfig()), detector=detector) as tracking:
        for output in tracking.iter_results(ordered_source_frames):
            print(output.frame_index, tracking.progress.processed_frames,
                  output.observation_count)
finally:
    detector.close()
```

The example requires existing trusted weights and real ordered source frames;
it does not implement a decoder, background job, persistence or GUI.
To keep exact DetectionResult evidence alongside tracking output for
later persistence, explicitly call detector.detect(frame), then
tracking.update(detected, frame=frame). ByteTrackTracker.requires_image is
False. Original FrameInput is optional and its pixels are not modified.

## Evidence integrity and compatibility

The adapter converts selected detections to a copied N x 6 axis-aligned
XYXY/confidence/class array. The backend's filtered-local detection index is
mapped to the original DetectionResult ordinal; a row's original class and
score are checked. The conversion restores the original detector confidence
and class name even when backend numeric representation differs slightly.
Tracking-estimated geometry is clipped to original frame bounds, and
nonfinite/degenerate/fully outside estimates are rejected rather than
replacing them with unrelated boxes. Duplicate IDs/associations, invalid
index, unexpected schema or class/score mismatch cause
InvalidTrackingResultError and require reset through the existing interface.

Ultralytics releases differ in two important ways.
- Some versions use globally allocated IDs and others use a per-instance ID
  iterator. The adapter subclasses BYTETracker and assigns an independent
  ID allocator to candidate track objects rather than editing the upstream
  package or resetting a global counter. Two UBAAS trackers can be used
  independently; each individual instance remains single-worker.
- Some versions slice candidate Boxes into confidence subsets before
  assigning indices. IndexedBoxes preserves the full selected-input
  ordinals across slicing; the adapter assigns these ordinals to candidate
  tracks, then maps back to the original unfiltered DetectionResult.
  Older array-based APIs append indices before slicing; newer versions also
  set complete-frame indices themselves. This avoids inferring associations
  from similar scores, class names or spatial proximity.
- Constructors with frame_rate and without it are supported. Output row
  format is checked at runtime. Integer identifiers are limited to
  2**24-1 because backend output uses float32; exhaustion requires a new
  session rather than accepting ambiguous rounded IDs.

The lower-level upstream tracker contracts may change. The versions
8.3.0, 8.3.200 and 8.4.251 are tested for the adapter; this does not certify
every intermediate or future release. Record the package versions in
research experiments.

## Track state, empty frames and research identity

Confirmed current detection-associated tracks are emitted as TrackState.TRACKED
with ObservationSource.DETECTION. Detection confidence is preserved,
tracking_confidence remains None (not an invented independent confidence
measurement), and proposed visibility is UNKNOWN (a detected box is not
proof of unobstructed visibility). Tentative tracks not yet confirmed by
the backend are not emitted. The backend decides track IDs and performs
aging, lost-state retention, removal and possible reactivation internally.
Actual empty results and frames with only nonselected classes still call
BYTETracker.update even though no current detection-associated rows may be
returned. Explicit lost, removed, predicted or unobserved domain output
and lifecycle review are planned for Phase 7.6, not fabricated now.

Track IDs are only session-scoped algorithm proposals. A successful reset
clears backend state, rotates the session token and allows the ID sequence
to restart; another existing tracker remains independent. A failed
stateful update requires reset. A service closes its owned tracker, not
the caller's detector. No Subject ID or UBAAS database Track ID is assigned,
and no track merges are automatically approved. Tracking output must
remain subject to researcher review.

## Verification

Run the new test modules and then the full existing regression suite:

```powershell
python -m pytest tests/test_bytetrack_config.py tests/test_bytetrack_tracker.py -q
python -m pytest tests/ -q
```

102 new tests do not require YOLO weights and include real ByteTrack on
synthetic ordered bounding boxes, threshold validation, motion and ID
continuity, reordered and filtered detection indices, second-stage low
score association, empty frames, recovery after short gaps, new IDs
after long gaps, reset isolation, sampled source metadata, malformed
backend results, typed errors, and cleanup.
One additional existing-style opt-in test feeds genuine YOLO output to
genuine ByteTrack on three repeated source frames. It uses
UBAAS_YOLO_WEIGHTS/UBAAS_YOLO_SAMPLE_IMAGE and the existing device option.
This checks interoperability, not real-world pedestrian re-identification,
occlusion accuracy, or benchmark quality.

No database changes. Real multi-object tracking is implemented, but
natural-video accuracy, GPU/inference performance, independent dataset
evaluation and explicit lifecycle/persistence remain subsequent work.

Actual verification (2026-12-21):

| Environment | Result for new suites |
| --- | --- |
| Ultralytics 8.3.0, NumPy 1.26.4, LAP 0.5.14, no YOLO opt-in | 102 passed, 1 skipped in 4.50 s |
| Ultralytics 8.3.200, NumPy 1.26.4, LAP 0.5.14, no YOLO opt-in | 102 passed, 1 skipped in 3.33 s |
| Ultralytics 8.4.251, NumPy 2.3.5, LAP 0.5.14, YOLO11n CPU opt-in | 103 passed in 8.16 s |

Final complete regression: **917 passed, 1 warning in 34.03 s** on
disposable PostgreSQL 16.2 UTF-8 with the existing migrations and genuine
YOLO11n CPU test setup. Alembic check: no new upgrade operations detected.
The warning is an installed anyio pytest-plugin deprecation, not a test failure.
User-reported prior Phase 7.3 Windows regression: 814 passed in 24.69 s.
Phase 7.4 Windows acceptance remains pending. With the optional real YOLO
checkpoint unset, expect six project-wide skips (911 tests not requiring
the opt-in checkpoint); the actual ByteTrack synthetic tests still run.

Next: **7.5 — BoT-SORT Integration**.

## Phase 7.5 shared implementation update

The tested Ultralytics compatibility layer (candidate ordinal preservation,
session-local ID allocation, input conversion and evidence validation) has
been extracted for reuse by actual BoT-SORT. ByteTrackConfig and
ByteTrackTracker remain public and unchanged in behavior. Select either
algorithm through create_tracker or direct construction, always using
separate sessions. See [BoT-SORT](BOTSORT.md).


## Phase 7.6 Lifecycle Update

Both MOT adapters support opt-in lifecycle output through
`emit_lifecycle=True` in their respective configuration.

Existing confirmed-only behaviour remains the default.
See [Track Lifecycle](TRACK_LIFECYCLE.md) for state semantics,
transition evidence, reset behaviour and verification commands.
