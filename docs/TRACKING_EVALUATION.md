# Phase 8.2 — IDF1 and HOTA Evaluation

## Purpose and scope

Evaluate raw ByteTrack / BoT-SORT observations against one independently
approved, exhaustive reference interval prepared in Phase 8.1. The metric
layer is independent of tracker implementation and does not modify
predictions, source videos, approved annotations, Track or Subject IDs.
Reference and prediction identities are separate local namespaces. Scores
measure agreement with the supplied reference, not a person's real-world
identity or the validity of behavioural observations.

## Installation

The single project requirements file now explicitly includes
`scipy>=1.13,<2` for optimal linear assignment. In the activated project
environment:

```powershell
python -m pip install -r requirements.txt
python -m alembic check
```

No new migration, model weights, training data or GUI changes. Phase 7.7's
existing tracking persistence tables must already be upgraded to head.

## Protocol: ubaas-mot-iou-v1

The exact machine-readable protocol identifier is `ubaas-mot-iou-v1`.
Results must have the same indices, dimensions and increasing timestamps
as the reference coverage; the tracker, session and detector name must
be consistent. The persisted service additionally verifies completed
source and tracking runs, original video/hash, sampling step and taxonomy
via TrackingReferenceService. The bare in-memory API cannot verify the
source hash of results that do not carry it: callers must independently
establish provenance. Missing frames fail closed; an approved empty
frame is included and may contain false positives.

By default, only detection-associated, confirmed (tracked) observations
in the declared taxonomy are scored. The metric compares the actual
tracker-estimated XYXY box, not the original detector box, uses continuous
image-space intersection-over-union (no inclusive-pixel correction), and
uses no confidence or visibility weighting. Explicit configuration can
include tentative observations and/or predicted geometry (including lost
state predictions); a tentative predicted observation requires both flags.
No fabricated geometry is added. Unobserved and removed observations never
count as detections.

Every input observation is accounted for in one mutually exclusive category,
in this priority order: outside taxonomy, unobserved, excluded tentative,
excluded predicted, evaluated. In-scope class/name conflicts fail closed.
An eligible predicted identity changing among in-scope classes fails
closed rather than silently subdividing the identity. Out-of-taxonomy
detections are not false positives because coverage is only exhaustive for
the declared taxonomy. Unmatched *detector* detections are not tracker
outputs. Include/exclude choices define the evaluation protocol and must
be identical in comparisons. Default confirmed-only should not be confused
with evaluating every output of arbitrary MOTChallenge trackers.

## Identification metrics

At the configurable IoU threshold (default 0.50), count every potential
reference/prediction identity pair with overlapping boxes satisfying
IoU >= threshold in the same frame. Find the global one-to-one mapping
of identities that maximizes the number of such matches using SciPy
linear assignment. IDTP is that maximum. IDFP = all evaluated prediction
boxes minus IDTP; IDFN = all reference boxes minus IDTP.

- IDP = IDTP / (IDTP + IDFP).
- IDR = IDTP / (IDTP + IDFN).
- IDF1 = 2 IDTP / (2 IDTP + IDFP + IDFN).

Use zero for an undefined ratio with denominator zero, retaining all
numerators and denominators through counts. A zero score on an empty
reference and empty prediction sequence is a convention, not a quality
judgment.

## HOTA and diagnostic sub-metrics

For each frame, compute the full IoU matrix S. To estimate temporal
alignment, for each identity pair accumulate S divided by the sum of
its row and column minus S, skipping denominators at or below machine
epsilon. Normalise these accumulated similarities by the union of both
identities' lifetime counts minus their accumulated similarity. The
resulting global alignment is multiplied by each frame's IoU matrix.
Optimal one-to-one assignment on this weighted similarity is performed
once per frame. For each of the 19 nominal thresholds 0.05, 0.10, ...,
0.95 retain assigned pairs meeting that threshold (TrackEval floating
point tolerance). Do not solve a new independent assignment at every
threshold.

At each threshold:

- TP/FP/FN are retained match count, unmatched predictions and unmatched
  reference boxes.
- DetA = TP / (TP + FP + FN); DetRe = TP / (TP + FN);
  DetPr = TP / (TP + FP).
- For each retained reference/prediction identity pair, let m be its
  match count, g the reference identity lifetime and p the predicted
  identity lifetime. AssA is the TP-weighted average of m/(g+p-m);
  AssRe the TP-weighted average of m/g; AssPr the TP-weighted average of m/p.
- LocA is mean IoU of matched boxes; the TrackEval convention is 1 when
  TP=0. Always inspect the TP count; LocA=1 in this case is not
  successful localization.
- HOTA = sqrt(DetA * AssA); OWTA = sqrt(DetRe * AssA).

Means of the **19 per-threshold values** are reported separately for each
sub-metric. HOTA is not sqrt(mean DetA * mean AssA). Except for the
documented LocA convention, empty denominators yield zero. Scores are
fractions, not percentages. All threshold rows and counts are retained.

Each declared class is matched independently. Overall metrics pool
class-specific counts and TP-weighted association/localization sums
before deriving metrics at each threshold (detection-weighted micro
pooling, not a macro average). No identities are matched across classes.
This phase evaluates one reference interval at a time; dataset-level
multi-sequence aggregation and comparisons are later work.

## Offline demonstration

```powershell
python -m scripts.evaluate_tracking demo
```

The same reference identity has two perfect boxes while the predictions
use different IDs in the two frames:

| Metric | Expected |
|---|---:|
| IDTP / IDFP / IDFN | 1 / 1 / 1 |
| IDF1 | 0.5 |
| DetA | 1.0 |
| AssA | 0.5 |
| HOTA | 0.7071067811865476 |
| LocA | 1.0 |

This is a numerical fixture, **not an observed tracking accuracy**.

## Evaluate a persisted completed run

After preparing a real, independent dataset manifest and running the
tracker on the same video and stride, replace example values with the
actual dataset path, reference ID and stored completed run ID.

```powershell
python -m scripts.evaluate_tracking run --dataset data/datasets/tracking_validation.json --reference-id reviewed-sequence --run-id 42 --output data/exports/tracking_metrics_run42.json
```

Optional flags: `--identity-iou 0.5`, `--include-tentative`,
`--include-predicted`. Without --output, the report is printed only;
with it, the target file is created exclusively and never overwritten.
The parent output directory must already exist. Reports include the
protocol, options, dataset/version/split/hash, reference/version/hash and
origin, frame/observation coverage, run and source-detection IDs,
backend/model version/configuration/weight hash (when available),
source hash and full metric tables.

Python API:
```python
from src.services import TrackingEvaluationService
from src.database.connection import SessionLocal
from src.tracking import load_tracking_reference_dataset

dataset = load_tracking_reference_dataset("data/datasets/tracking_validation.json")
report = TrackingEvaluationService(SessionLocal).evaluate_run(
    run_id=42, dataset=dataset, reference_id="reviewed-sequence"
)
print(report.metrics.overall.identity.idf1)
print(report.metrics.overall.hota.hota)
```

## Verification and limitations

Run ordinary tests with the unified environment:
```powershell
python -m pytest tests/test_tracking_evaluation.py tests/test_tracking_evaluation_service.py -q
python -m pytest tests/ -q
```

Optional independent check, in a separate verification Python environment
with UBAAS requirements and TrackEval 1.3.0 installed (not in the project
requirements):

```powershell
python -m pip install trackeval==1.3.0
python -m scripts.verify_tracking_metrics --cases 300 --seed 8271
```

This compares six ID metrics and twelve HOTA arrays on deterministic
random synthetic sequences, with independent scalar IoU construction.
No challenge-specific preprocessing is included. This is not official
MOTChallenge evaluation or evidence of real-world urban performance.
A reported metric is not a substitute for independent expert review,
held-out site evaluation or behaviour/event accuracy. Identity switches
and fragmentation are separately implemented in 8.3, occlusion/lost
scenarios in 8.4, comparisons and tuning in 8.5, resource/performance
regression in 8.6. A dense identity/IoU matrix exceeding 10 million cells
is rejected explicitly; memory/runtime can grow significantly for long
sequences below this cap. Don't split a study interval after seeing
results merely to improve metrics. The input/output evidence is not
modified.

## References

- Ristani et al. (2016). Performance Measures and a Data Set for
  Multi-Target, Multi-Camera Tracking. DOI: 10.1007/978-3-319-48881-3_2.
  https://arxiv.org/abs/1609.01775
- Luiten et al. (2021). HOTA: A Higher Order Metric for Evaluating
  Multi-object Tracking. IJCV 129, 548–578.
  https://doi.org/10.1007/s11263-020-01375-2
- TrackEval reference tool: https://github.com/JonathonLuiten/TrackEval
  (version 1.3.0 used as an external differential verification tool;
  no reference tool source code shipped with UBAAS).


## Phase 8.3 — Temporal continuity audit

The shared prediction-selection and validation path now supports
[Tracking Continuity](TRACKING_CONTINUITY.md), a separately versioned
CLEAR-style frame matching protocol. IDF1 and HOTA reports retain their
prior meaning/schema; continuity TP/FP/FN can differ because
matching objectives differ. Frame-level events distinguish missed
reference evidence, absence-only recovery and ID switches. The
previous TrackEval differential comparison and demo revalidated.


## Phase 8.6 — Exact sparse identity optimization

Global identity matrix allocation is avoided when the class-level Cartesian
product exceeds 250,000 cells. Positive global HOTA alignment is accumulated
over the original full sequence; IDF1 positive-edge components are solved
independently. The metric protocol, class isolation, prediction eligibility,
thresholds and per-frame HOTA assignment are unchanged. Per-frame and connected
component resource bounds and a positive-pair cap still apply. See
TRACKING_PERFORMANCE.md for details and regression scope.
