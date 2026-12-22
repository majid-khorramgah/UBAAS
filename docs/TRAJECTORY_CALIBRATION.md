# Phase 11.7 — Calibration-aware Movement Analysis

## Research interpretation and assumptions

The original stored trajectory is an **image-plane centre** path. A pedestrian
bounding-box centre lies above the ground and is not generally a valid ground
contact point. This phase never turns these centres into metres implicitly.
It retains the existing image-plane report and generates a separate metric
report only for reviewed ground contact points on a supported calibrated plane.

Use a fixed camera, original image dimensions, nominal CFR video, and a single
approximately planar ground region without a camera cut/zoom/movement over
the declared frame interval. Survey the local metric coordinate system and use
image measurements in matching coordinates (if lens distortion is material,
calibration landmarks and contacts must be consistently rectified before use;
distortion correction itself is not implemented here). Do not apply a single
planar calibration to stairs, sloped transitions, moving cameras or multiple
views. Calibration validity is a researcher declaration, not automatic scene
verification. Ground contacts are separately reviewed by the researcher.

## Calibration model

CalibrationSpec is a scoped, immutable, versioned JSON-compatible definition:
project/video identifiers, dimensions, inclusive frame interval, coordinate
frame label, reviewer and reason, fixed-camera/planar confirmation, a
user-declared maximum residual tolerance in metres, 4–64 surveyed controls
and 3–64 independent check landmarks. All landmarks must be distinct; check
points must be inside the convex hull of controls and noncollinear. The check
landmarks must be independently measured, not generated from the estimated
matrix. Their independence is a research procedure, not something software
can prove from values alone.

Normalized DLT (SVD) estimates a planar 3x3 homography H from controls only.
For an image coordinate (x,y), multiply H by [x,y,1] and divide the two first
components by the third to obtain local ground X,Y in metres. Reject
degenerate/ill-conditioned/ambiguous fits, a projective horizon crossing the
control hull, unstable projection and control/check residuals above the
declared maximum. Retain the matrix, control/check residuals, check RMSE and
SHA-256 of the canonical input descriptor. No default universal tolerance.

Only the convex hull of control landmarks is supported; this is a conservative
interpolation region, not automatic evidence that every pixel physically lies
on the ground. Keep points on the surveyed ground patch. Separate calibrations
should be used for different valid regions/time spans; this API accepts exactly
one calibration per analysis request. Signed local metre axes are supported.
Heading is counterclockwise from local +X toward +Y; not compass bearing or
body orientation.

## Workflow

1. Survey ground landmarks and independent checks in metres, record assumptions,
   actual project/video scope and valid frame interval.
2. Keep the versioned calibration input JSON with the research data, run offline
   validation and retain the output and fingerprint. The shipped example is
   synthetic and must NOT be applied to an actual video as-is.
3. Preview stored trajectory and optional source bounding-box bottom-centre
   ground-contact proposals. These are only suggestions; occlusion/truncation
   or box errors can make them unsuitable. Manual points offer no automatic
   ground contact. Correct or omit unverifiable positions.
4. Explicitly approve reviewed GroundContact frame/x/y points with the original
   reviewed Track revision, pseudonym and reason. Scope and revision are checked
   on analysis; unreviewed contacts do not generate metres. Only active stored
   frames in the selected window are eligible.
5. Produce calibrated report. Review the coverage and all unavailable statuses
   before interpreting results. Re-run after edits with a new approved review.

```powershell
python -m scripts.validate_trajectory_calibration --calibration docs/examples/trajectory_calibration.example.json
```

```python
import json
from pathlib import Path
from src.database.connection import SessionLocal
from src.trajectory import calibration_from_dict
from src.services import CalibratedMovementService, GroundContactReview, GroundContact

service = CalibratedMovementService(SessionLocal)
scope = (project_id, video_id, track_id)  # actual DB identifiers
calibration = calibration_from_dict(json.loads(Path("actual_calibration.json").read_text()))
preview = service.preview_ground_contacts(*scope)
# Researcher inspects the image, accepts/corrects each proposal or omits it.
# reviewed_contacts must contain real, reviewed GroundContact values.
review = GroundContactReview(*scope, preview.image_report.track_revision,
    tuple(reviewed_contacts), confirmed=True, reviewer_id="R01",
    reason="Reviewed ground-plane pedestrian contacts")
report = service.analyze_stored(*scope, calibration=calibration, ground_review=review)
# report.image_report: original pixel path
# report.points, report.segments: independent metric information and statuses
# report.calibration_sha256: reproducibility fingerprint
```

analyze_stored without calibration or confirmed contacts still returns
image-plane report, but metric fields are None where unavailable. Invalid
calibration or mismatched/obsolete review fails explicitly, never silently
falls back. Frames outside calibration interval, projected points outside
control hull and missing reviews are marked individually. Consecutive observed
pairs only under the existing MotionPolicy (default max_frame_gap=1); a larger
explicit policy permits straight observed-pair displacement across its allowed
gap, not reconstructed walking distance. No interpolation over unknown points.
Metric distance is chord length; speed is distance / elapsed nominal seconds.
Stationary threshold in metres suppresses heading only, not the displacement.
Aggregate distance and elapsed time sum measured segments only; mean speed
is their quotient, not mean of instantaneous speeds. Measured segment fraction
is measured / all observed pairs, not fraction of video duration. Zero measured
segments yields None distance/speed, rather than a misleading zero. Do not
interpret partial distance as entire travel distance.

Reports are immutable in-memory values, serializable via dataclasses.asdict.
Calibration definitions are explicitly loaded from JSON, not stored in a new
database table. Save the actual input, report and review with the research
data for reproducibility. No automatic calibration, world-coordinate
persistence, interactive GUI, uncertainty interval, geographic map, metric
accuracy claim on real data, or model training in this stage. No requirements
or migration changes; Alembic head remains 1160a1e00001.

Next: Phase 11.8 — Trajectory integration tests.
