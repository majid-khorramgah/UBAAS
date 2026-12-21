
# Detection and Tracking Integration Contract

## 1. Purpose

This document defines the architectural contract between
the UBAAS Detection and Tracking modules.

The integration must remain independent of specific
detection and tracking algorithms.

## 2. Detection Output

The Detection module provides one DetectionResult
for each processed video frame.

DetectionResult contains:

- frame_index
- timestamp
- frame_width
- frame_height
- detections
- model_name
- processing_time_ms

Each Detection contains:

- bbox
- class_id
- class_name
- confidence

Bounding boxes use XYXY pixel coordinates relative
to the original frame dimensions.

## 3. Tracker Input Contract

The Tracking module should consume DetectionResult
objects through a common tracker interface.

Proposed method:

    tracking_result = tracker.update(detection_result)

The tracker must preserve frame and timestamp information.

The tracker must support frames containing zero detections.

## 4. Tracking Output

The Tracking module will provide a TrackingResult
containing frame metadata and a collection of
TrackObservation objects.

Each TrackObservation should contain:

- tracker_id
- bbox
- confidence
- class_id
- class_name

The exact tracking data models will be defined
during the Tracking architecture phase.

## 5. Identity Separation

UBAAS distinguishes three identity concepts:

- tracker_id: algorithm-generated tracking identifier.
- Track ID: UBAAS trajectory record identifier.
- Subject ID: research-level person identity.

These identifiers must not be treated as interchangeable.

Re-identification and Subject assignment must never
automatically merge identities without researcher approval.

## 6. Coordinate Convention

All Detection and Tracking bounding boxes use:

    x1, y1, x2, y2

Coordinates are measured in pixels relative to
the original video frame.

## 7. Timestamp and Frame Integrity

The frame_index and timestamp from DetectionResult
must be preserved by the Tracking module.

Frames with no detections must still be passed
to the tracker when processing sequential video.

## 8. Model Independence

Detection output must not expose model-specific
objects or framework-specific tensors.

Tracking must consume the standardized DetectionResult
rather than depending directly on YOLO or Ultralytics.

## 9. Database Independence

Detection and Tracking inference interfaces should
remain independent of database persistence.

Database repositories and persistence services
will handle storage separately.

## 10. Architectural Principle

AI proposes.
Researcher reviews.
Researcher corrects.
System learns from approved data.

## 11. Phase 7.1 implementation update

The proposed contract above is now implemented through model-independent
TrackingInput, TrackObservation and TrackingResult. DetectionResult remains
the required detector evidence; TrackingInput can also carry the matching
original FrameInput for a pixel-requiring backend. The interface method and
exception types are specified in Phase 7.2.

The previously proposed generic confidence field is replaced by explicit
detection_confidence (present only for a current associated detection) and
optional independent tracking_confidence. ObservationSource distinguishes
detection, predicted and unobserved; TrackState and VisibilityStatus are
separate. Original detector ordinal, class and confidence are validated
against the exact DetectionResult; no fabricated detection evidence is
attached to a predicted or unobserved track. Unobserved lost/removed tracks
do not have a bounding box. Tracker-estimated boxes remain original-frame
XYXY and are validated against the frame dimensions.

tracking_session_id scopes algorithm tracker_id values. Neither is the UBAAS
Track ID or Subject ID. Cross-frame sequence/lifecycle/identity management
is not implemented by single-frame domain models. Existing detection pipeline
and database remain unchanged. See [Tracking models](TRACKING_MODELS.md) for
the actual fields, invariants, examples, verification and acceptance.

## 12. Phase 7.2 interface implementation update

The shared TrackerInterface now defines update(detection_result, *, frame=None)
accepting either a DetectionResult or TrackingInput, and guarded reset/close.
A requires_image capability lets pixel-dependent trackers require the actual
matching FrameInput. True empty detection frames are forwarded to the
backend. A base-generated session token is used for result scope, and output
metadata/associations are validated. Failed backend updates or invalid
outputs require successful reset before reuse; no automatic retry is done.
The next service will own cross-frame continuity and sequence policy.
See [Tracker interface](TRACKER_INTERFACE.md).

## 13. Phase 7.3 tracking service implementation update

TrackingService connects existing DetectionService or precomputed results to
TrackerInterface. For raw FrameInput it checks sequence metadata before
inference and forwards the exact detector result plus matching source frame.
For existing evidence it normalizes DetectionResult or TrackingInput. The
default sequence is contiguous, with explicit fixed stride available for
sampled inputs; timestamps strictly increase. True empty detection results
are forwarded and missing frames are not synthesized. The original source
frame metadata is preserved. Reset starts an independent tracker session,
clearing successful-prefix progress. Source identity and exact detector
configuration must still be managed by the caller. No track storage or
research identity mapping is performed.
See [Tracking service](TRACKING_SERVICE.md).

## 14. Phase 7.4 ByteTrack adapter implementation update

Actual Ultralytics ByteTrack now consumes standardized DetectionResult
through TrackerInterface and TrackingService. One configured detector
class is selected per execution; filtered input indices are mapped through
the confidence subsets back to original DetectionResult ordinals.
Detector score/class/name remain exact original evidence. Empty actual
detector frames advance backend state. To enable low-confidence association,
configure the detector threshold to retain candidates down to the
ByteTrack lower threshold; previous global detector defaults remain unchanged.
See [ByteTrack integration](BYTETRACK.md).

## 15. Phase 7.5 BoT-SORT adapter implementation update

UBAAS uses the same original detector evidence and shared Ultralytics
candidate ordinal mapping for ByteTrack and BoT-SORT. The latter requires
the matching original frame whenever camera-motion compensation is
enabled, not another detector inference. It supports detection-only no-GMC
mode and a distinct session for each algorithm selection. Appearance
Re-ID remains deferred and identity/behaviour research approval boundaries
are unchanged. See [BoT-SORT integration](BOTSORT.md).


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


## Phase 8.2 — Tracking evaluation

IDF1/HOTA compare raw tracker-estimated boxes to independent approved
reference boxes. The default confirmed detection-associated policy and
optional tentative/predicted inclusion are recorded in every report;
unmatched raw detector detections are not tracker predictions.
See [Tracking Evaluation](TRACKING_EVALUATION.md).
