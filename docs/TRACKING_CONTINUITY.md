# Phase 8.3 — ID Switch and Fragmentation Analysis

## Purpose

Add an actionable error audit to Phase 8.2's sequence-level IDF1 and HOTA.
The research aim is to identify discontinuities in the observable evidence
used to annotate behaviour and intervals, not to infer the identity of a
real person. The analysis is read-only and does not change predictions,
research Track/Subject IDs, reviewed annotations or reference identities.

## Protocol

Protocol identifier: `ubaas-mot-continuity-v1`. Reuses Phase 8.2's
`ubaas-mot-iou-v1` evidence selection, strict frame and taxonomy
validation, in-scope class separation and continuous XYXY IoU geometry.
The shared selection code is extracted rather than duplicated. The
existing IDF1/HOTA report schema and results are unchanged.

All frame indices, dimensions and timestamps must align with the approved
reference coverage. One sequence, one tracking session, one tracker and
one detector name. Persisted evaluation also requires a completed run
and validates source video ID/hash, sampling step and run provenance.
The in-memory API does not independently verify the source hash.

Default: detection-associated confirmed observations in the declared
taxonomy; optionally include tentative and/or predicted boxes. Unobserved
and removed observations supply no geometry. Exclusion counts are
mutually exclusive, with the same priority as Phase 8.2. Each class
is matched independently. Neither reference visibility fraction nor
prediction confidence weights the assignment.

### Matching at each sampled frame

- Reuse the same configurable IoU threshold (default 0.50) as the
  identity options; in this protocol that parameter is a **frame match
  threshold**, not a global IDF1 assignment.
- A pair is eligible at IoU >= the threshold. Prioritize eligible
  pairs matched in the immediately previous sampled frame.
- For remaining choices, maximize summed IoU with a one-to-one
  assignment. The priority weight is greater than the maximum
  possible sum of overlaps for a frame, so this optimizes preservation
  of eligible consecutive matches first. This does not separately
  maximize the number of matches among assignments of equal continuity.
- IDs are sorted before solving. Exact objective ties can depend on
  the assignment library version; record environment versions when
  comparing study results.
- Empty reference or prediction frames reset consecutive-match
  preference. Last-known identity history is kept separately for
  computing switches after gaps. An empty approved frame is not an
  omitted sample.

These are CLEAR-style temporal associations, different from both the
global IDF1 identity assignment and the HOTA association-weighted
assignment. The audit's TP/FP/FN are therefore not expected to equal
HOTA or IDF1 counts.

### ID switch (IDSW)

A currently matched reference identity has a different tracker ID
from its last match anywhere in the approved interval. The first
match is not a switch. Reacquisition with the same tracker ID is not a
switch. Switching two identities in a single frame counts as two events.
Each switch records reference/class IDs, previous/current tracker IDs,
original frame indices and timestamps, missed/absent reference sample
counts between assignments, and new match IoU.

### Fragmentation and reference absence

A recovery is a match after at least one sampled frame without a match
for the same approved reference identity. The intervening samples are
partitioned into:

- **Missed reference samples:** the reference contains the identity,
  but no eligible tracker box was assigned to it.
- **Absent reference samples:** the exhaustive reference contains no
  box for the identity. There is no positive reference evidence at the
  sample; this does not prove that the person physically left the scene.

A recovered gap counts as one fragmentation if it includes at least one
missed reference sample, regardless of how many such misses occur or
whether absent reference samples also occur in between. An absence-only
gap is a separate recovery, not a fragmentation. A switch may occur
with or without fragmentation; a fragmentation may recover under the
same or a different tracker ID. Report both, not their sum as a single
error count.

Leading and trailing misses are reported separately but do not count as
fragmentations (a prior and later successful match are both required).
A never-matched trajectory assigns all missed reference samples to
leading misses; trailing misses are zero. Longest consecutive missed
samples resets on every match or absence in the reference. These counts
are *sample counts*, not elapsed seconds or unsampled source frames.
Use the original indices, timestamps and frame step to interpret gaps.
No occlusion, physical departure or track failure cause is inferred.

### Per-reference and aggregate statistics

For each reference identity: first/last reference and matched frames,
reference/matched/missed samples, coverage fraction, all matched tracker
IDs, switches, recovered fragmentations, absence-only recoveries,
leading/trailing misses and longest consecutive missed samples.

Coverage categories use matched/reference samples:
- Mostly tracked (MT): at least 80%.
- Mostly lost (ML): below 20%.
- Partially tracked (PT): between 20% and less than 80%.
- Never tracked is a subset of ML, not an additional disjoint class.

For each declared class and for count-pooled overall results: track
counts, TP/FP/FN, IDSW, fragmentation, absence-only recoveries, MT/PT/ML,
never tracked, precision, recall, mean matched IoU and MOTA-style ratio
`1 - (FN + FP + IDSW)/(TP + FN)`. The MOTA-style ratio can be negative;
it is null when no reference boxes exist. Mean matched IoU is null when
there are no matches. Precision/recall use zero for empty denominators.
All frame-level matched ID pairs/IoUs, missed reference IDs and
unmatched tracker IDs are preserved for audit. Overall metrics pool
counts and match-weighted IoU; no macro averaging or cross-class identity
matching. Separate reference intervals are not aggregated in this stage.

## Try the deterministic demonstration

```powershell
python -m scripts.analyze_tracking_continuity demo
```

Six frames with one reference ID (101). In frame 4 the reference is empty.

| Frame | Reference ID | Tracker ID | Interpretation |
|---:|---:|---:|---|
| 0 | 101 | 1 | First association |
| 1 | 101 | 2 | ID switch |
| 2 | 101 | none | Missed reference evidence |
| 3 | 101 | 2 | Fragmentation recovery, same ID |
| 4 | none | none | Reference absence |
| 5 | 101 | 3 | Absence-only recovery and ID switch |

Expected: TP=4, FP=0, FN=1, IDSW=2, fragmentation=1,
absence-only recovery=1, coverage=0.8, MOTA-style=0.4. This is purely
a known-answer synthetic fixture, not tracking performance.

## Audit a completed stored run

Replace example values with a real independently reviewed reference
manifest, reference ID and corresponding completed run:

```powershell
python -m scripts.analyze_tracking_continuity run --dataset data/datasets/tracking_validation.json --reference-id reviewed-sequence --run-id 42 --output data/exports/continuity_run42.json
```

Optional flags: `--match-iou 0.5`, `--include-tentative`,
`--include-predicted`. The output is printed; optional file output
creates a new file without overwriting an existing file. Parent directory
must already exist. Reports retain dataset/version/split/hash, reference
version/hash, origin, source and completed-run details/configuration,
coverage, protocol, options and event tables. Sample-level error records
are reference-relative hypotheses for analysis, not automatic corrections.

Python:
```python
from src.database.connection import SessionLocal
from src.services import TrackingContinuityService
from src.tracking import load_tracking_reference_dataset

ds = load_tracking_reference_dataset("data/datasets/tracking_validation.json")
report = TrackingContinuityService(SessionLocal).analyze_run(42, ds, "reviewed-sequence")
print(report.analysis.overall.identity_switches)
print(report.analysis.overall.fragmentations)
```

## Verification and limits

No new requirements, model assets, schema or migrations. SciPy from
Phase 8.2 is reused. Run:

```powershell
python -m pytest tests/test_tracking_continuity.py tests/test_tracking_continuity_service.py -q
python -m pytest tests/ -q
python -m alembic check
```

Optional independent check, in a separate verification Python environment
with UBAAS requirements and TrackEval 1.3.0:

```powershell
python -m pip install trackeval==1.3.0
python -m scripts.verify_tracking_continuity --cases 300 --seed 8371
```

This comparison checks six aggregate values on a deliberately restricted
compatible subset: GT identities present throughout, every frame has
predictions, no competing overlaps. Four thresholds are exercised.
The main UBAAS protocol additionally tests ambiguous overlaps, empty
frames, absence-only/mixed gaps, exact boundaries and separate classes.
Do **not** claim complete equivalence to TrackEval CLEAR. TrackEval
1.3.0 skips certain temporal resets on globally empty sides, counts
fragmentation across some reference absence gaps, and uses a strict
greater-than 80% MT boundary in its code, while the UBAAS protocol
explicitly uses previous sampled frame continuity, reference-present
misses and at-least-80% coverage as described above. Those choices
require a separately named protocol. No challenge-specific
ignore/distractor processing is performed.

The metric uses a dense IoU matrix per class per frame (10-million-cell
guard inherited from Phase 8.2); detailed report storage scales with
frames, identities and matches. Long-video performance and multi-sequence
aggregation remain later work. Empirical accuracy, independent expert
reference quality, held-out environments, and behaviour annotation
agreement remain to be verified. No automatic subject linking is made.

Next: Phase 8.4 — Occlusion and Lost-Track Scenarios.

## References

- Dendorfer et al. (2021). MOTChallenge: A Benchmark for Single-Camera
  Multiple Target Tracking. IJCV. https://doi.org/10.1007/s11263-020-01393-0
- TrackEval CLEAR implementation:
  https://github.com/JonathonLuiten/TrackEval/blob/master/trackeval/metrics/clear.py
  (version 1.3.0 used as an external verification tool; not included).
