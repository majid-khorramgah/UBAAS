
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
