# Phase 9.9.5 — Threshold and Policy Evaluation

Protocol: `ubaas-local-continuity-policy-evaluation-v1`.

## Purpose

Compare local continuity candidate generation policies on fixed, independently
labelled source data. The two parameters are maximum positive temporal gap
(seconds) and maximum endpoint Euclidean distance (pixels). These are local,
camera-dependent spatial/temporal gates, not calibrated appearance thresholds,
physical distances, identity scores or cross-camera Re-ID. Each policy
regenerates the full candidate batch with the existing generator and ranks it
using the existing deterministic review order. The evaluator does not train,
mutate, link, approve or persist tracks, candidates or subjects.

## Inputs and experiment contract

- Construct a `PolicyEvaluationCase(scope, split, dataset, spans)` for one
  completed fixed-camera source tracking session. Scope must come from source
  metadata independently of reference labels. The reference is the existing
  versioned `ReferenceDataset`; every track endpoint named by a reference pair
  must occur in the supplied immutable span tuple. References describing
  missing source tracks must be evaluated separately, not silently excluded.
- Only explicitly declared `development` or `validation` cases are accepted.
  All cases in one experiment use the same split and at most one session per
  video ID. The evaluator cannot establish real source completeness,
  annotation authenticity or independence of clips/people/sites. The caller
  must enforce those properties, keep holdout/test data separate, and not
  relabel test cases as validation. Video IDs alone do not prove disjointness.
- `build_candidate_policy_grid` builds a unique Cartesian grid of finite positive
  gap/distance values, sorted ascending. Defaults for the generator's budgets
  remain unchanged; all trials must have identical input, pair and candidate
  caps. Duplicate policies and conflicting duplicate spans are rejected;
  exact duplicate spans are counted and collapsed by the existing generator.
- At most 100 cases, 100 policies, 1,000 policy/case evaluations and 100,000
  ranking summaries are allowed. The per-run pair-check cap and global
  `max_total_pair_checks` (default 1,000,000) bound scanning work. The generator
  receives the smaller of the per-run cap and remaining total budget; if the
  budget is exhausted before a later run begins, the experiment fails closed
  even if that next run might have required zero checks. An incomplete scan
  never yields a partial report. An output cap is different: it retains the
  ranked prefix and explicitly reports omitted eligible proposals.

## Example (synthetic)

```python
from dataclasses import asdict
import json
from src.reid import (
    PolicyEvaluationCase, build_candidate_policy_grid,
    evaluate_candidate_policies, load_reference_dataset, select_candidate_policy,
)

# source_scope and spans are obtained from a single completed source run.
dataset = load_reference_dataset("docs/examples/reid_reference_dataset.example.json")
case = PolicyEvaluationCase(source_scope, "development", dataset, tuple(spans))
grid = build_candidate_policy_grid((1.0, 2.0), (5.0, 20.0), max_candidates=100)
report = evaluate_candidate_policies((case,), grid, top_ks=(1, 5, 10))
print(json.dumps(asdict(report), indent=2, allow_nan=False))

# Optional, illustrative criteria only; never applied automatically.
choice = select_candidate_policy(
    report,
    min_recall=0.5, min_precision_lower_bound=0.4, min_labelled_coverage=0.5,
)
```

The example reference must correspond to source tracks and scope, and the
above numeric thresholds are only demonstration values. For a runnable
synthetic input and actual generated report, see
`docs/verification/phase_9_9_5_policy_example.json`.

## Outputs and interpretation

Every trial retains per-video counts, metrics, ranking summaries, input/unique
span counts and pair checks. Metadata records the source scope, reference ID,
annotation source, version, original reference SHA-256 and a SHA-256 of a
canonical JSON representation of the ordered source spans (exact coordinate
and timestamp integer ratios). The digest is a reproducibility fingerprint,
not proof that annotations or the original tracking evidence are authentic.
The report records the complete tested policies, cutoff tuple, split,
per-trial scan counts, eligible/retained/omitted counts and global scan budget.

Pooled confusion counts sum over videos, then the existing metrics API
calculates ratios on the total (micro aggregation). Macro precision, recall,
F1 and label coverage average each video's defined ratio with equal weight;
each macro result includes `defined_cases`, so missing denominators are
not silently converted to zero. Zero-denominator metrics return None (JSON
null). Precision bounds use all retained proposals:

- lower bound = definite true positives / retained count;
- upper bound = (true positives + uncertain + unlabelled) / retained count.

Unknown labels remain unknown, not negatives. Known-positive recall includes
missed reference pairs regardless of threshold exclusion or output cap.
The bounds are logical extremes under unknown labels, not confidence
intervals. Results measure queue quality and workload, not identity recognition
accuracy. Per-video ranking is the original global queue, not a gallery
retrieval benchmark. Do not pool rankings by concatenating different videos.

## Optional policy selection

No selection occurs during evaluation. A separate decision aid accepts three
explicit minima (pooled known-positive recall, pooled conservative precision
and pooled definite-label prediction coverage, all within [0, 1]). Undefined
metrics never qualify, including when the minimum is zero. Among feasible
trials it minimizes retained proposal count; ties favor higher known-positive
recall, higher conservative precision, then ascending gap and distance. If
none qualifies, return None rather than silently relaxing constraints.
This choice is not applied, persisted, or approved. Pooled constraints may
hide weak individual videos; inspect per-case/macro metrics and validate on
independent footage before configuring any real system. No universal thresholds
or real-data performance are established by the synthetic verification.

No new requirements, model files, database tables or migrations.
