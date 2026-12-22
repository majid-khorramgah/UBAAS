# Phase 9.9.6 — Error Analysis and Failure Cases

Protocol: `ubaas-local-continuity-error-analysis-v1`.

## Purpose and input contract

Diagnose the retained **local continuity** proposal queue with independently
labelled directed pairs. This is not an appearance-recognition or cross-camera
identity benchmark. The evaluator does not change tracks, subjects, review
decisions, reference labels, media, model weights, or database state.

Use `analyze_candidate_errors(batch, reference, spans=..., scope=...)` with
the immutable `CandidateBatch`, original source span tuple and independent
video/session scope. In contrast to Phase 9.9.5 policy experiments, this
diagnostic accepts reference tracks that do not occur in the supplied spans
so their absence is visible rather than silently filtered. It does not prove
why a span is missing (e.g. detection failure, slicing, tracking or annotation
error). Source scope is mandatory even if the batch and spans are empty.

The existing candidate validator checks protocol, counters, canonical IDs,
ranks, order and proposal evidence. Next the analyzer regenerates the original
queue using the supplied spans and the original policy, including scan limits
and output cap, and requires exact batch equality. A failed/incomplete replay
produces no report. A matching replay is necessary for diagnosing omissions,
but is not proof of the authenticity/completeness of the underlying tracking
run; unmatched span differences may leave the same queue. The caller must
retain and independently verify original source metadata and reference labels.

## Pair outcomes

The report covers exactly the **union** of retained ordered pairs and explicit
reference pairs, with no inferred pairs or negatives. Retained rows keep their
original ranks/IDs; absent rows have null rank and ID, and are ordered by
(previous tracker ID, following tracker ID) after the retained rows.

| Reference label | Retained | Not retained |
| --- | --- | --- |
| positive | true_positive | false_negative |
| negative | false_positive | true_negative |
| uncertain | uncertain_retained | uncertain_not_retained |
| absent | unlabelled_retained | not reported |

Confusion counts agree with `evaluate_candidates` from Phase 9.9.1.
An absent explicitly negative pair is TN in that reference universe, not
proof that all negative links were examined. Unknown labels remain unknown.

## Missed-positive diagnosis

Each false negative receives exactly one primary operational reason, evaluated
in this precedence order (matching the scan and proposal gates):

| Priority | Reason | Evidence |
| --- | --- | --- |
| 1 | missing_both_spans / missing_previous_span / missing_following_span | Required original span(s) absent |
| 2 | non_positive_time_gap | following first timestamp <= previous last timestamp |
| 3 | gap_threshold | gap exceeds the maximum temporal gate |
| 4 | non_increasing_frame | following first frame <= previous last frame |
| 5 | distance_threshold | endpoint Euclidean distance exceeds the pixel gate |
| 6 | output_cap | pair passes all gates, but the reproduced retained queue omitted it |

A pair can violate several gates; the first operational gate is the primary
reason. The report does not assert a causal mechanism of the underlying
tracking error or person identity. Equality to a positive threshold passes.
For a pair with both spans, measurements use the previous span's last and
following span's first direct observations, not a trajectory interpolation.
Frame gap and time gap can be zero or negative; a non-finite distance due to
numerical overflow is represented as null with `distance_overflow=true`,
and treated as exceeding the finite spatial gate. Missing endpoint evidence
has null measurements and explicit previous/following presence flags.

False positives have known negative reference labels. No underlying cause
is inferred. The report provides `alternative_successors` and
`alternative_predecessors`: counts of other retained proposals sharing the
same previous or following track, excluding the current retained proposal.
For an absent pair the counts include every retained alternative. These are
review ambiguity indicators, not probabilities, ground-truth identity
conflicts or proof that competition caused an error.

## Output and reproducibility

`ErrorAnalysisReport` preserves immutable detailed diagnostics, all eight
reason counts (including zeros), the uncertain-not-retained count, false
positives with alternatives, original queue/cap/scan/input counters and
reference confusion counts. It records the original policy, scope, candidate
protocol, original ordered-span SHA-256 (same canonical encoding as Phase
9.9.5), and semantic reference SHA-256 (reference ID, scope, sorted directed
labels). The semantic reference digest is *not* the original file hash;
retain the actual reference dataset version and file SHA-256 separately.

Diagnostic row limit: 100,000 by default; callers can lower it but cannot
raise it. It bounds the distinct union of retained/reference rows; an overrun
raises instead of dropping cases. Replay is bounded by the original generator
policy's input/pair limits. Empty cases are valid with explicit source scope.

```python
from dataclasses import asdict
import json
from src.reid import analyze_candidate_errors, load_reference_dataset

dataset = load_reference_dataset("docs/examples/reid_reference_dataset.example.json")
# batch, original_spans and source_scope must come from the same source run.
report = analyze_candidate_errors(
    batch, dataset.reference, spans=tuple(original_spans), scope=source_scope,
)
print(json.dumps(asdict(report), indent=2, allow_nan=False))
```

See `docs/verification/phase_9_9_6_error_example.json` for generated synthetic
evidence covering all eight operational miss categories. This is a software
verification fixture, not a claim of real-world accuracy or a calibration
recommendation. Use independently annotated data for research results.
Do not tune policies using sealed test or holdout diagnoses.

Existing dependencies, model weights, database schema and migrations unchanged.
