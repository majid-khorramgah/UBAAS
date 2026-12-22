# Phase 11.2 — Centre-Point and Direction Calculation

## Purpose

Convert an observed XYXY bounding box into a traceable image-plane trajectory point and compute observed-pair displacement and motion direction. Raw detections, tracking proposals and evidence, researcher box revisions, existing trajectories and Subject assignments remain unchanged. The result is a read-only preview, not a researcher approval or persistence command.

## Coordinate convention and formulas

Use the original video image coordinate system from Phase 11.1: x grows to the right, y grows down, origin top-left. The centre of a valid bounding box (x1,y1,x2,y2) is ((x1+x2)/2,(y1+y2)/2). Implementation uses the difference form to avoid overflowing the addition of two large finite coordinates. The box must be strictly positive-sized, finite, nonnegative, and if dimensions are supplied it must fit the original image bounds. Edge coordinates [0,width] and [0,height] are supported. No rounding to integer pixels.

For consecutive valid observed points A and B in strict ascending frame/time order:

- dx = B.x - A.x, dy = B.y - A.y (pixels).
- distance = hypot(dx, dy), elapsed = B.timestamp - A.timestamp (seconds).
- average image-plane speed = distance / elapsed (pixels/second).
- direction = degrees(atan2(dy, dx)) modulo 360, image-plane clockwise from right.
- unit vector = (dx/distance, dy/distance), only if direction is defined.

| Movement | Angle |
| --- | ---: |
| Right | 0° |
| Down | 90° |
| Left | 180° |
| Up | 270° |

Example: a centre moves from (20,40) to (23,44) in 0.04 s. Displacement is (3,4) pixels, distance 5 pixels, direction about 53.13°, average speed 125 px/s.

## Policies and missing evidence

`MotionPolicy(max_frame_gap=1, stationary_threshold_px=0.0)` is immutable. Default requires successive frame numbers; an observed pair separated by more than the maximum frame gap is reported with status `gap`. The start/end frame, elapsed time and gap length are retained, but all displacement, speed, direction and unit vector fields are null. No interpolation or invented point is added. A larger explicit max_frame_gap permits an average endpoint displacement across that many frames; it is not evidence of continuous observation or continuous motion.

If displacement magnitude <= stationary_threshold_px, status is `stationary`. Direction and unit vector are null rather than a misleading 0°. Measured displacement, distance and speed remain available, including small nonzero values below the threshold. This threshold is pixels per observed pair, not a behavioural classification threshold or real-world speed threshold. Empty/one-point sequences have no segments. Invalid, duplicate or reversed frame/time ordering and nonfinite numeric results are rejected, not silently sorted or corrected.

## Pure API

```python
from src.trajectory import centre_point, point_from_box, calculate_motion, MotionPolicy

centre = centre_point(10, 20, 30, 60, width=320, height=240)
a = point_from_box(frame_number=0, timestamp=0.0, coordinates=(10,20,30,60),
                   source="research_box", box_revision_id=1)
b = point_from_box(frame_number=1, timestamp=0.04, coordinates=(13,24,33,64),
                   source="research_box", box_revision_id=2)
segments = calculate_motion((a, b), policy=MotionPolicy())
```

Pure value objects validate shape and provenance field consistency, not database existence or identity. The repository/service handles database scope.

## Scoped PostgreSQL calculation service

```python
from dataclasses import asdict
from src.database.connection import SessionLocal
from src.services import TrajectoryCalculationService

service = TrajectoryCalculationService(SessionLocal)
# Replace illustrative IDs with real project/video/Track IDs.
report = service.preview_boxes(1, 1, 1, first_frame=0, last_frame=300)
# Explicitly select a completed algorithm run and its local tracker ID:
# report = service.preview_tracking(1, 1, 1, run_id=5, tracker_id=3)
# Existing active stored points, without changing their coordinates:
# report = service.analyze_stored(1, 1, 1)
result = asdict(report)
```

All three methods use a fresh, PostgreSQL REPEATABLE READ, READ ONLY transaction, validate project/video/Track scope and known positive video fps/dimensions/duration, and return immutable report/point/segment values. The report includes owner Track revision, source, requested frame window, policy and explicit run/tracker identifiers (when applicable). The frame window is inclusive; max_points defaults to 10,000 and must be 1..10,000. If the result would exceed the limit, the entire request is rejected; choose a smaller interval, and include the shared boundary point when combining segment reports. No automatic pagination/truncation. A stored point is individually validated against its evidence via the existing repository (potential additional DB queries per point); large-video profiling is future work.

- **preview_boxes:** use only active current research boxes and their matching active current bounding-box journal revision IDs. Missing/mismatched current revision or invalid geometry/time raises a validation error. Deleted boxes do not produce points. Historical revisions of previously previewed boxes remain identifiable.
- **preview_tracking:** explicitly supplied algorithm run + local tracker ID, belonging to the selected video's completed tracking and detection runs with nominal CFR timestamps. Only actual detection-associated observations are used; predicted and unobserved observations are excluded. Detection-associated observations can still have unknown/occluded visibility: detection association is not a visibility certificate. Restrict to the Track's time interval and requested frame window; check frame dimensions and derived point metadata. Tracking confidence, when present, stays separate from detection confidence. No matching of tracker IDs to research identities is performed, and the preview is not an approved relationship.
- **analyze_stored:** use existing active research trajectory points, preserving manual coordinates and provenance rather than recalculating their centres. Inactive points are excluded from analysis; frame gap policy controls whether neighboring active samples can form a segment.

The preview does not automatically combine raw and research-box sources or overwrite a stored trajectory. It works for historical archived Tracks as a read-only report. Future reviewed ingestion must explicitly establish the source-to-Track association, use existing locking and revision rules, and preserve approval history. The calculation does not write point, direction, speed or reviewer records. Track revision is contextual snapshot evidence, not a future write authorization.

## Research interpretation and limitations

Motion direction is movement of the bounding-box centre, not gaze, body orientation, destination, entry/exit direction, geographical heading or behaviour inference. Perspective, camera motion, occlusion and changing box shape can shift the centre independently of ground motion. Units are image pixels and seconds; real-world speed/distance require calibration and scientific validation, planned for Phase 11.7. Point editing/recovery is planned for 11.5/11.6; entry/exit semantics for 11.3. No new schema migration, dependency or model/checkpoint required; head remains 1110a1e00001.

## Verification

Pure numerical cases and real PostgreSQL integration test the eight angle octants, invalid/overflow values, threshold semantics, gap policy, source provenance, current/deleted/corrected box revisions, project/video/run scope, absence of writes, stored manual point preservation, read-only snapshot settings, limits and regression against Phase 11.1/Track guards.
