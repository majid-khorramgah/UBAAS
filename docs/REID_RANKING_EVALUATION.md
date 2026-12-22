# Phase 9.9.4 — Candidate Ranking Evaluation

Protocol: `ubaas-local-continuity-ranking-v1`.

## Purpose and inputs

Evaluate the review order of retained, directed local continuity proposals
from one fixed-camera video and tracking session. This is not an OSNet
person-search benchmark, an identity probability, per-query CMC/mAP, or a
measure of cross-camera identity. No identities, tracks, reference labels or
review states are written. The evaluator never changes the candidate order.

Use an immutable `CandidateBatch` from Phase 9.6 and an independent
`EvaluationReference` from Phase 9.9.1/9.9.2. An explicit tuple of 1–1000
strictly increasing positive integer cutoffs is accepted; default (1, 5, 10).
Validation uses the same candidate evidence validator as the human review
queue, including protocol, counters, canonical IDs, rank order, duplicates,
endpoint evidence and policy. Nonempty batches must match reference scope.
Empty batches require the caller to supply the actual video/session scope
from source metadata; the empty candidate data alone cannot prove it.

```python
from dataclasses import asdict
import json
from src.reid import evaluate_candidate_ranking, load_reference_dataset

# batch is the immutable result of generate_continuity_candidates(...)
dataset = load_reference_dataset("docs/examples/reid_reference_dataset.example.json")
result = evaluate_candidate_ranking(
    batch, dataset.reference, top_ks=(1, 5, 10), scope=(1, "s")
)
print(json.dumps(asdict(result), indent=2, allow_nan=False))
```

The example scope is for the synthetic example dataset only. In actual use,
obtain the source scope from the completed tracking run, not by simply copying
the expected reference scope. Retain the dataset version and SHA-256
alongside the report, together with the candidate batch/source identity and
policy; the result carries the reference ID and scope, not a full experiment
provenance manifest.

## Metric definitions

For cutoff k, let n = min(k, retained candidate count). Let TP, FP, U and M be
the counts of positive, negative, uncertain and missing-reference labels in
the first n original ranked proposals. Let P be the number of known positive
directed reference pairs, whether retrieved or not.

| Field | Definition |
| --- | --- |
| k, retrieved_count, shortfall (property) | requested cutoff, n, k - n |
| true_positive, false_positive | TP, FP |
| uncertain_predictions, unlabelled_predictions | U, M (neither is a known negative) |
| missed_reference_positives | P - TP |
| judged_precision | TP / (TP + FP) |
| recall_at_k | TP / P |
| labelled_prediction_coverage | (TP + FP) / n |
| precision_lower_bound | TP / n |
| precision_upper_bound | (TP + U + M) / n |

All zero-denominator ratios are None (JSON null). Judged precision is not
standard fully judged Precision@K when labels are incomplete. The lower and
upper bounds bracket precision among the actually retrieved n items assuming
unknowns could be wrong or correct; they are not confidence intervals. When
all retrieved pairs are definitely labelled they coincide with ordinary
precision on those n items. These are not fixed-k padded metrics; a shortened
queue is explicitly reported. Recall is relative only to the known positive
reference set, not a guarantee of recall over every true continuity pair.
Uncertain/unlabelled candidates occupy their ranks and are never removed
before taking a prefix.

The report also records reference positive/negative/uncertain totals, retained
and eligible counts, omitted candidate count and first known positive rank
over the entire retained queue (None when absent). An omitted candidate is
not scored or assigned a fabricated rank. The first-known-positive rank does
not imply that preceding unknown pairs are negatives. No MRR or mAP is
claimed: this protocol has a single global queue rather than independent
retrieval queries. For all retained rows the counts, judged precision, recall
and coverage agree with the Phase 9.9.1/9.9.3 evaluator.

## Worked example (synthetic)

Four retained ranks have labels uncertain, positive, unlabelled, negative.
A second positive reference is not retrieved.

| k | n | TP | FP | U | M | judged precision | recall | coverage | precision bounds |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 1 | 0 | 0 | 1 | 0 | null | 0 | 0 | [0, 1] |
| 2 | 2 | 1 | 0 | 1 | 0 | 1 | 0.5 | 0.5 | [0.5, 1] |
| 3 | 3 | 1 | 0 | 1 | 1 | 1 | 0.5 | 1/3 | [1/3, 1] |
| 4 | 4 | 1 | 1 | 1 | 1 | 0.5 | 0.5 | 0.5 | [0.25, 0.75] |
| 10 | 4 | 1 | 1 | 1 | 1 | 0.5 | 0.5 | 0.5 | [0.25, 0.75] |

The queue's first known positive is rank 2. Top-10 has shortfall 6.

## Limitations and reproducibility

After validation, label lookup and prefix evaluation use linear work in the
reference, retained batch and cutoff count; only cutoff summaries are stored
in addition to the lookup. Rank validation does not authenticate the original
tracker run or prove completeness of omitted candidates. The current rank is
a heuristic based on time gap, pixel distance and deterministic tracker-ID
tie-breaks. This stage makes no real-data accuracy claim. Threshold selection
requires development/validation data, with separate held-out reference labels;
do not choose thresholds using the test split. Human review remains mandatory.
No requirements, model weights, schema or migration changes.
