# Phase 6.3.5 — Detection Evaluation

## Objective

Evaluate a completed detection run against independently reviewed, exhaustive
bounding-box reference annotations. The metrics are deterministic and the
evaluation service reads the existing PostgreSQL data without modifying it.
Predictions must never be treated as ground truth just because the detector
or run has completed.

    Reviewed reference JSON + completed detection run
        -> identity and coverage validation
        -> class-aware IoU matching
        -> precision / recall / F1 and AP / mAP
        -> versioned JSON evaluation report

## Reference annotation format (schema version 1)

Use the original video pixel coordinate system and original zero-based frame
indices. An approved frame must include every reference object of **each
declared evaluation class**. A reviewed frame with no such objects explicitly
contains an empty boxes array. Do not mark an unreviewed/partially annotated
frame exhaustive.

See [synthetic schema example](examples/detection_reference.example.json).
The example deliberately has a placeholder video ID and source hash, and
invented boxes for explaining the schema. It is not genuine research ground
truth. Replace them with actual independently reviewed data before using
the CLI. A real reference document has exactly these top-level fields:

```json
{
  "schema_version": 1,
  "reference_id": "reviewed-test-set",
  "reference_version": "v1",
  "video_id": 1,
  "source_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "classes": [{"class_id": 0, "class_name": "person"}],
  "frames": [
    {
      "frame_index": 0,
      "frame_width": 100,
      "frame_height": 100,
      "validation_status": "approved",
      "exhaustive": true,
      "boxes": [{"class_id": 0, "bbox_xyxy": [0, 0, 10, 10]}]
    },
    {
      "frame_index": 2,
      "frame_width": 100,
      "frame_height": 100,
      "validation_status": "approved",
      "exhaustive": true,
      "boxes": []
    }
  ]
}
```

- Reference IDs and versions identify the independently reviewed reference
  revision. Source SHA-256 must match the captured source hash of the
  detection run, and video IDs must match. A previous run without a source
  hash cannot be evaluated with this service; do not fabricate one.
- Reference boxes contain class IDs, not model confidences, predicted IDs,
  subject identities or track IDs. Coordinates are XYXY, continuous pixel
  edges, finite, positive-area and inside declared frame dimensions.
- Classes and frames must be unique and nonempty lists; boxes may be empty.
  The parser rejects extra/missing fields, duplicate JSON keys, invalid
  numbers, undeclared class IDs and any frame not marked approved/exhaustive.
- The flags are declarations by the researcher, not authentication or proof
  of annotation quality/exhaustiveness. Reference creation/editing,
  annotator identity, independent inter-annotator checks, ignore/crowd
  regions and ground-truth version governance belong to later work.
- Class IDs and exact class names must agree between reference and predictions
  for evaluated classes. Predictions of other classes are ignored and counted
  explicitly. A class declared in the reference but absent from all approved
  frames remains in operating-point counts if predicted.
- Reference matching uses original frame indices and dimensions, not
  rounded time or playback time. Reports include stored prediction timestamps
  and the run timestamp basis. Nominal-FPS timestamps are not true VFR PTS.

## Evaluation scope and read-only service

`DetectionEvaluationService(SessionLocal).evaluate_run(run_id, reference, options)`
requires a completed run with matching source hash/video ID. It fetches only
the explicitly approved frame indices in bounded queries within one
PostgreSQL repeatable-read, read-only snapshot. An approved frame missing from
the run is an error (not a false negative); a stored empty detection result
is valid and can produce false negatives. Other stored frames are excluded
from evaluation, and the total and excluded count are reported. This avoids
counting unreviewed objects as false positives. Do not compare scores for
different reference scopes as if the test data were identical.

The calculation runs outside the database session. No model is loaded, no
video is decoded, no source files are rehashed, no run data are written and
no annotations are approved. Source hash reflects captured provenance,
not a new verification of current media bytes. One report evaluates one
video/run; multi-video pooled AP, dataset split enforcement and class
taxonomy/ignore-region harmonisation are not yet implemented.

## Metric protocol

Protocol identifier: `ubaas-detection-evaluation-v1`.

### Intersection over Union (IoU)

Continuous XYXY areas, with no inclusive-pixel +1 convention:
intersection area divided by union area. Touching edges have IoU zero.

### Matching

For each class, rank all supplied stored predictions by descending confidence,
then original frame index and original detection ordinal for equal scores.
For each prediction choose the highest-IoU unmatched reference of the same
class and original frame at or above the threshold; equal IoU ties prefer
earlier reference-box order in that frame. Each prediction/reference can
participate in at most one match. No cross-frame or cross-class matching.
This is confidence-ranked greedy detection matching, not maximum-cardinality
or global Hungarian matching. Duplicated predictions cannot increase recall.
The same deterministic ranking is used across the approved frame scope.

### Operating-point counts

Defaults: IoU >= 0.50 and confidence >= 0.25 (both inclusive).
Keep only predictions meeting the confidence threshold at this point:

- TP: eligible matched prediction.
- FP: eligible unmatched prediction in a declared class.
- FN: unmatched reference object.
- Precision = TP/(TP+FP).
- Recall = TP/(TP+FN).
- F1 = 2TP/(2TP+FP+FN).

Each undefined zero-denominator quantity is JSON null, not an arbitrary
perfect score (or a fabricated zero). A positive reference with no
predictions has recall and F1 zero, precision undefined. A fully empty
reference/prediction class has all three undefined.
The overall operating point pools counts (micro), and per-class and
per-frame results are reported as well. In report fields named
stored_prediction_count, only evaluated-class predictions within the
reviewed scope are counted; ignored_prediction_count counts other classes
within that scope. These totals count all stored predictions, regardless of
the operating confidence cutoff.

### AP, mAP and score curves

For each class and IoU threshold repeat the deterministic matching using
all available **stored** predictions in that class, independent of the
operating confidence threshold. Rank by confidence and form cumulative
precision/recall. Replace precision at each rank with the maximum precision
at that rank or any later rank. Average this interpolated precision at 101
recall samples, 0.00, 0.01, ..., 1.00; unreachable recall samples contribute
zero.

AP is undefined (null) when the class has no reference positives and zero
when it has reference positives but no stored predictions. Mean AP averages
over classes with reference positives only; the count of such classes is
reported. No reference positives in any class means mAP is null.
FPs in zero-support classes remain in operating-point micro counts.

Default AP IoUs: 0.50, 0.55, ..., 0.95 (ten thresholds).
The report provides AP per class/IoU, class mean AP, mAP per IoU,
mean_ap across selected IoUs, map_50 and map_75 if those thresholds are
included, and map_50_95 only for the exact default threshold set.
All metrics use the 0–1 scale; multiply by 100 for percentages.

This is the explicit UBAAS 101-point protocol, **not an implementation of
the official COCO evaluation suite**. It does not implement COCO
crowd/ignore regions, area ranges or maxDet benchmarks. AP is based on
available stored predictions, already restricted by the original detector
confidence threshold, NMS and maximum detections. Changing the evaluation
confidence threshold cannot recover excluded predictions. Preserve the
run configuration, use a suitably low inference score cutoff for AP, and
use the same model-run/filter policy and independent reference when comparing
research results. Do not report this as an official benchmark or infer model
quality from passing software tests. Actual research accuracy remains
unmeasured until a held-out, approved reference is available.

## Report and reproducibility

A report contains protocol and threshold configuration, run ID/video/model
name and version, run status, weight/source hashes, configuration/environment,
timestamp basis and finished time; reference ID/version and SHA-256 of
canonical normalized reference JSON; evaluated/excluded frame counts, scoped
metrics and a SHA-256 fingerprint of original ordered predictions in the
evaluated frames (index, timestamp, dimensions, model, class, confidence,
coordinates; processing time is excluded because it does not affect scores).
Canonical reference JSON sorts classes and frames by ID/index but retains
within-frame box order for tie handling. The report does not include pixels,
video/weight bytes, or claim approvals. No database evaluation table or
schema migration is required. Save/version reference JSON and reports
alongside your research protocol.

See [synthetic known-answer verification](verification/phase_6_3_5_synthetic_evaluation.json).
It contains invented reference and predictions, not real YOLO measurements.
It has TP=1, FP=2, FN=1; Precision=1/3, Recall=1/2, F1=0.4,
AP and mean AP=51/101 (one of two references found, with first prediction
correct). This is an auditable numerical example, not publication evidence.
The global ranking and candidate overlaps currently fit in memory; batch
reading does not imply constant-memory AP for large benchmark datasets.

## Usage

Pure Python API (no database required) uses DetectionReference,
DetectionResult instances, DetectionEvaluationOptions, and evaluate_detections.
The pure evaluator requires exactly one DetectionResult for every reference
frame, no duplicates or extras, consistent source dimensions and one model
name. The database wrapper additionally enforces persisted run/source
identity and excludes unreviewed run frames.

```python
from src.database.connection import SessionLocal
from src.detection import load_detection_reference, DetectionEvaluationOptions
from src.services import DetectionEvaluationService

# Use actual completed run ID and independently reviewed reference JSON.
reference = load_detection_reference(reference_path)
report = DetectionEvaluationService(SessionLocal).evaluate_run(
    run_id, reference, DetectionEvaluationOptions(iou_threshold=0.5,
                                                   confidence_threshold=0.25),
)
print(report.metrics.operating_point, report.metrics.mean_ap)
```

CLI (read-only database, JSON report to stdout by default):

```powershell
python -m scripts.evaluate_detections --help
```

Optional actual research/dev evaluation after you prepare valid reference
annotations and know the completed run ID (replace the variables and use a
new output path):

```powershell
$runId = 1
$reference = "data/datasets/reviewed_detections.json"
python -m scripts.evaluate_detections --run-id $runId --reference $reference --iou 0.5 --confidence 0.25 --output detection_evaluation.json
```

--ap-ious can set a custom threshold list, e.g. --ap-ious 0.5 0.75.
The CLI never overwrites an existing output or the reference file.
Use the report path only if report creation succeeds (exit 0; errors exit 1).

## Acceptance and verification (2026-12-21)

No new runtime dependency, requirements file, Docker change or migration.
Use the same migrated dedicated development/test PostgreSQL database:

```powershell
python -m alembic current
python -m alembic check
python -m pytest tests/test_detection_evaluation.py tests/test_detection_evaluation_service.py -q
python -m pytest tests/ -q
python -m scripts.evaluate_detections --help
```

- Prior Windows full suite confirmed by user: **444 passed in 55.15 s**.
- Review database: isolated UTF-8 PostgreSQL 16.2; existing migrations applied,
  head 30b6c3d00101; no new upgrade operations detected.
- New evaluation suite: **76 passed in 2.22 s**.
- Complete review suite: **520 passed in 16.56 s**, including previous genuine
  YOLO11n CPU inference/persistence opt-in tests. This phase added no
  opt-in test; without UBAAS_YOLO_WEIGHTS the four existing real tests skip
  (516 passed, 4 skipped). No new media or model weight is distributed.
- Unit tests cover known IoU values, exact AP interpolation and IoU sweep,
  empty/duplicate/missing detections, class/frame isolation, deterministic
  ties, micro/macro metrics, threshold semantics, reference parsing and
  validation. PostgreSQL tests cover completed-run eligibility, provenance
  identity, explicit reference coverage, paged reads, repeatability, run
  isolation and report CLI paths. Fixtures commit unique synthetic test
  projects and clean them up by project; abrupt test termination may leave
  projects named "UBAAS 6.3.5 test ...". Do not run these tests on a production
  research database.
- Real-world accuracy, actual researcher reference labels, benchmark parity,
  large reference-set throughput, GPU and Windows acceptance for this phase
  remain unverified. No accuracy claim is made.

Next: **Phase 7.1 — Tracking Data Models** (per the 23-phase roadmap).
