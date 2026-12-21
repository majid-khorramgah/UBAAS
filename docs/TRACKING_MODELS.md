# Phase 7.1 — Tracking Data Models

## Purpose

Define the model-independent per-frame contract between the existing detector
and future tracker implementations. ByteTrack, BoT-SORT, a test backend and
future trackers should produce the same domain types. This is data
architecture, not a tracker implementation or tracking persistence schema.

    DetectionResult + optional original FrameInput
        -> TrackingInput
        -> future TrackerInterface / TrackingService
        -> TrackingResult
             -> TrackObservation (per algorithm track in this source frame)
        -> future tracking persistence and human review

## Identity separation

| Identifier | Scope and meaning |
| --- | --- |
| tracking_session_id | Opaque application-side token for one tracker execution |
| tracker_id | Nonnegative algorithm-generated integer, local to that session |
| detection_index | Original zero-based ordinal in this frame's DetectionResult.detections |
| DetectionRecord.id | Persisted raw detector observation ID; resolved later, not the ordinal |
| UBAAS Track ID | Research trajectory/database record ID, assigned in later track management |
| Subject ID | Researcher-approved subject identity, never inferred automatically here |

The same algorithm tracker ID may appear in successive frames in one
session, or have a completely unrelated meaning in a different session.
The future tracker service must allocate a fresh session token when
starting or resetting an execution (for example a UUID) and preserve it
throughout that execution. A token is not a database primary key. This
phase validates within one frame only; it does not allocate IDs, ensure
cross-frame uniqueness beyond the session convention, or manage transitions.
No Subject IDs or UBAAS Track IDs occur in tracking inference models. A
tracker ID is not a unique-person count or a reliable research identity.
Re-identification and identity assignment require researcher review.

## Public types

Import from `src.tracking`.

### TrackingInput

- detection_result: existing DetectionResult (required; including empty
  detections).
- frame: optional original FrameInput, for a backend that needs pixels or
  motion/appearance context. Its frame index, timestamp, width and height
  must exactly match detection_result.
- Convenience properties: frame_index, timestamp, frame_width, frame_height,
  detection_count, has_image.

Detection-only processing may use persisted detector results without images.
A pixel-requiring backend must request the actual matching source frame and
not invent pixels. The optional NumPy array is caller-owned mutable data;
the frozen wrapper validates metadata without copying or serializing it.
No tracker interface or backend-specific image preprocessing is added here.

### TrackObservation

The parent TrackingResult supplies original frame index, timestamp,
dimensions, tracker name and session scope. Observations hold:

| Field | Meaning |
| --- | --- |
| tracker_id | Nonnegative integer, local algorithm ID |
| class_id / class_name | Class from associated input detection, or last known class for nonassociated states |
| bbox | Original-frame XYXY BoundingBox, or None for unobserved tracks |
| source | ObservationSource: detection, predicted, unobserved |
| state | TrackState: tentative, tracked, lost, removed |
| visibility | VisibilityStatus: visible, occluded, lost, unknown (default unknown) |
| detection_index | Original detection ordinal if directly associated; otherwise None |
| detection_confidence | Actual associated detector confidence; otherwise None |
| tracking_confidence | Optional separately defined normalized tracker confidence; None when unavailable |

Confidence values must be finite in [0,1], and missing values stay None.
A zero score is distinct from a missing score. Backend scores must not be
presented as calibrated probabilities or automatically copied from the
detector to the tracking-confidence field. The backend adapter must
document its policy if it supplies tracking confidence.

Coordinates reuse the existing detection BoundingBox domain type.
Bounding boxes can be tracker-filtered/estimated while the associated
detection ordinal, class and score must refer to the unchanged input.
No automatic clipping, resizing or trajectory interpolation occurs.
Conveniences center and bottom_center return points in image pixels
(or None when bbox is absent). The bottom-center is an image-space proxy
near the feet, not calibrated world coordinates.

### Source, lifecycle and visibility validation

| source | box | Current detection index/score | Allowed state |
| --- | --- | --- | --- |
| detection | Required | Required | tentative, tracked |
| predicted | Required | Both None | tentative, tracked, lost |
| unobserved | None | Both None | lost, removed |

No observation without direct detection evidence may claim visible.
A direct detection-associated observation may not claim lost visibility.
Unknown is the default, because detector association or absence does not
prove physical visibility or occlusion. An explicit occluded status is a
proposal requiring evidence/review, not automatically inferred from an
empty detection list. A removed state is a tracker lifecycle event, not
proof that a person left the camera. The unobserved record has no fabricated
bounding box; a predicted bbox is explicitly marked as estimated.

TrackState values represent algorithm states; visibility is an independent
proposal, and uncertain research identity is a separate later concern.
Transition policies, empty-frame state aging, reset and recovery are
implemented in later stages, not by these single-frame data types.

### TrackingResult

| Field | Meaning |
| --- | --- |
| frame_index / timestamp | Exact original metadata from DetectionResult |
| frame_width / frame_height | Original dimensions |
| detection_model_name | Input detector model name |
| input_detection_count | Number of original detector observations |
| tracker_name | Backend/algorithm name |
| tracking_session_id | Session namespace token |
| observations | Immutable tuple of TrackObservation sorted by tracker_id |
| processing_time_ms | Nonnegative finite tracker processing time (not detector time) |

All metadata and scores are validated; dimensions positive, frame index
and timestamp nonnegative. Every non-null track box must fit within
the original dimensions. A tracker ID occurs at most once in one frame,
and one current input detection may be assigned to at most one tracker
ID. Association indices are checked against input_detection_count. The
result may be empty even when input detections exist (unassigned detections),
and may contain predicted/unobserved tracks when there are zero detections.

Use `TrackingResult.from_detection_result(...)` to inherit and validate
exact source metadata. A direct constructor cannot check source evidence
it has not received; call `validate_against(detection_result)` before using
a result returned by a future backend. This validates original index,
timestamp (including its original convention), dimensions, source model
name, detection count and exact associated class/name/detector score.
Detection index is not a database ID and should refer to the original
order even when the adapter filters/remaps detector inputs.

Convenience properties: observation_count, has_observations,
matched_detection_count, unmatched_detection_count,
unmatched_detection_indices, predicted_count, unobserved_count.
get_observation(tracker_id) returns the matching observation or None.
Counts are per-frame algorithm proposals, not counts of unique people.

## Example (synthetic only)

```python
from src.detection import BoundingBox, Detection, DetectionResult
from src.tracking import (
    TrackObservation, TrackingResult, ObservationSource, TrackState,
)

detections = DetectionResult(
    frame_index=10, timestamp=0.4,
    frame_width=640, frame_height=480,
    detections=(Detection(BoundingBox(10, 20, 55, 120), 0, "person", 0.9),),
    model_name="example-detector", processing_time_ms=12.0,
)

# Fake algorithm IDs only; not a real tracking inference.
observations = [
    TrackObservation.from_detection(
        tracker_id=1, detection=detections.detections[0], detection_index=0,
    ),
    TrackObservation(
        tracker_id=2, class_id=0, class_name="person",
        bbox=BoundingBox(100, 50, 150, 140),
        source=ObservationSource.PREDICTED, state=TrackState.LOST,
    ),
]

result = TrackingResult.from_detection_result(
    detections, tracker_name="example-tracker", tracking_session_id="demo-session",
    observations=observations, processing_time_ms=1.0,
)
assert result.matched_detection_count == 1
assert result.predicted_count == 1
assert result.get_observation(2).detection_confidence is None
```

The example shows the contract only. The numeric IDs, boxes, times and
scores are invented, not ByteTrack/BoT-SORT output, ground truth or real
trajectory evidence.

## Integration and future responsibilities

- Continue to consume standardized DetectionResult, not Ultralytics tensors
  or backend-specific track objects. TrackingInput is an optional wrapper for
  the exact original image; the public update method is specified in 7.2.
- Preserve original frame and timestamp. Timestamp interpretation remains
  the detection run's convention (nominal FPS is not verified VFR PTS).
  A sequential tracker must receive real empty frames; an unprocessed frame
  is not an empty DetectionResult. Selection/stride and sequence continuity
  checks belong to the tracking service and lifecycle stages.
- No changes to existing DetectionResult, database Track/Subject models,
  repository schema, detection evaluation or the video pipeline.
- Later persistence must associate output with video/detection/tracking run
  provenance, preserve frame/box lineage, and distinguish raw tracker
  proposals from researcher-managed trajectories and subjects.
- No detection or tracker algorithm is installed/implemented by this step;
  no motion model, embedding, association across frames, GUI, data writes,
  trajectory editing, identity assignment, real tracking accuracy or IDF1/HOTA
  measurement is performed.

## Acceptance and verification (2026-12-21)

- User-reported Windows regression for 6.3.5: **520 passed in 61.25 s**.
- New offline tracking-model tests: **115 passed in 0.33 s**. They exercise
  the input adapter, identity separation, frame metadata, state/source/
  visibility rules, bounds, original detector association, confidence
  validation, empty/missing evidence, deterministic ordering, immutability,
  serialization and lookup/count properties.
- Complete review suite: **635 passed in 9.76 s** on isolated PostgreSQL 16.2
  and existing real YOLO11n CPU opt-in. Existing Alembic migrations applied,
  head 30b6c3d00101; schema check found no new upgrade operations.
- With existing real-model opt-in enabled, expect 635 passes; without it,
  four earlier real-inference tests skip (631 passed, 4 skipped). All 115
  new tests require no database or model weights. Existing full-suite tests
  still require the dedicated migrated PostgreSQL development/test database.
- No new dependencies, requirements file, Docker or database migration.
  Windows regression for this step, real tracker outputs, long-video
  tracking, GPU tracking and identity/trajectory accuracy remain unverified.

```powershell
python -m pytest tests/test_tracking_models.py -q
python -m pytest tests/ -q
```

Next: **7.2 — Tracker Interface and Exceptions**.

## Phase 7.2 interface integration update

TrackerInterface now owns generation of the opaque session namespace token
on initialization and rotation after a successful reset; the future
TrackingService should use this token rather than create a separate one.
The public update accepts DetectionResult (with optional matching
FrameInput) or TrackingInput; output validation checks inherited metadata,
original association evidence, tracker name and current session. Backend
failures/invalid outputs require reset before reuse. No model fields have
changed. See [Tracker interface](TRACKER_INTERFACE.md). Phase 7.1 Windows
acceptance was confirmed by the user: 635 passed in 49.44 s.

## Phase 7.3 service update

TrackingService now enforces cross-frame ordering, fixed stride, strictly
increasing timestamps, stable dimensions and detection-model name per
execution. It consumes the existing models unchanged and reports immutable
frame-wise progress; it does not infer a subject identity or treat repeated
tracker IDs as a count of unique research participants. See
[Tracking service](TRACKING_SERVICE.md).

## Phase 7.4 ByteTrack adapter update

The first concrete tracker adapter now emits TrackingResult using the
existing model contracts. Confirmed ByteTrack rows use original detector
association, class and confidence, and bounded tracker-estimated geometry.
Independent tracking confidence remains None; visibility remains UNKNOWN.
Internal lost/removed state is not yet surfaced in domain output (Phase
7.6). No research identity is assigned. See [ByteTrack](BYTETRACK.md).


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


## Phase 8.1 — Independent tracking reference data

Reference preparation now checks completed persisted tracker outputs against
versioned, approved/exhaustive sequences with independent reference IDs,
original frame coverage and captured source SHA-256. The preparation
service is read-only and does not assign research identity or compute
metrics. See [Tracking Reference Datasets](TRACKING_REFERENCE_DATASETS.md)
for native JSON, curated MOT subset conversion, split checks and CLI.
