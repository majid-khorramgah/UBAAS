# Phase 9.9.7 — Evaluation Reporting and Export

Report protocol: `ubaas-local-continuity-research-report-v1`.
Bundle protocol: `ubaas-reid-evaluation-export-v1`, schema version 1.

## Report construction

`build_research_evaluation_report` combines the previous error/replay,
metric and ranking evaluators for a **single source video/session** and a
versioned independent reference. It records an explicit experiment ID, a
declared split, reference file version/annotation source/SHA-256,
source scope, canonical ordered-span and reference-label fingerprints,
original policy, scan/retention/cap counters, metrics, every reason summary
and rank prefix. The included error analysis replays the supplied queue and
does not change the data or identities.

Optionally supply a tuple of comparison policies to calculate the Phase
9.9.5 grid on the exact same source spans/reference. These comparisons require
all referenced source tracks to be present, as in Phase 9.9.5. The single-case
diagnostic without a grid still reports missing spans explicitly. Comparison
is permitted only on declared development or validation data. A declared
test split is supported for fixed-policy reporting but rejects comparison;
the caller must establish that the chosen policy was fixed before test
evaluation and that actual split/annotation independence is sound. The
software cannot authenticate these assertions.

For multi-video policy experiments, pass the existing immutable
`PolicyEvaluationReport` from `evaluate_candidate_policies` directly to
the exporter. It preserves all case and trial results; it does not concatenate
rankings across videos or introduce an automatic policy selection.

```python
from src.reid import (
    build_research_evaluation_report, export_evaluation_report,
    verify_evaluation_export,
)

# batch, dataset, original_spans, source_scope are from the same source run.
report = build_research_evaluation_report(
    "development-run-01", batch, dataset,
    spans=tuple(original_spans), scope=source_scope, split="development",
    top_ks=(1, 5, 10),
)
manifest = export_evaluation_report(report, "data/exports/reid_run_01")
assert verify_evaluation_export("data/exports/reid_run_01") == manifest
```

The parent directory must already exist; the output directory must be new.
Files include no raw footage, images, appearance embeddings, subject names,
or source file paths automatically. Video/session identifiers and, when
opted in, pair-level tracker IDs can still be sensitive pseudonymous research
data. Review researcher-supplied metadata before sharing.

## Bundle format

| File | Contents |
| --- | --- |
| report.json | Versioned full structured report (diagnostics omitted by default) |
| summary.csv | Single-case experiment/reference/source, policy, counters, counts and metrics |
| ranking.csv | Single-case original Top-K prefixes, counts and shortfall |
| miss_reasons.csv | Single-case eight primary miss categories (including zero counts) |
| diagnostics.csv | Optional single-case per-pair outcomes, IDs/ranks, measurements, alternatives |
| policy_sources.csv | Policy grid source/reference provenance per case |
| policy_trials.csv | Policy grid budgets, counts, pooled/macro metrics and precision bounds |
| policy_cases.csv | Per-policy per-video metrics and workload |
| policy_ranking.csv | Per-policy per-video original rank prefixes |
| manifest.json | Expected payload filenames, byte sizes, SHA-256 digests and format flags |

Policy tables are present only when the report includes a comparison or is a
standalone policy grid. A standalone grid has no single-case tables. The
optional diagnostics table and JSON diagnostics require an explicit
`include_diagnostics=True`; a summary export still includes counts, digests
and reference metadata. JSON is UTF-8, deterministic sorted keys, finite
numbers only, undefined ratios and absent optional values as null.
CSV uses UTF-8 with BOM, comma delimiters, LF records, blank cells for None
(not zero), and ordinary numeric values for actual negative measurements.
Text beginning with common spreadsheet formula triggers is prefixed with an
apostrophe; import untrusted CSV text as text for additional protection.
JSON preserves original strings. No formatting/worksheet dependencies are
added; CSV is intended for analysis tools, including Excel imports.

The output manifest is written last and serves as the completion marker.
The caller supplies a byte budget (64 MiB default, up to 128 MiB) covering
all payloads and manifest; it is a serialized output size limit, not a
working-memory limit. The exporter calculates payloads before creating the
output directory, never overwrites an existing destination (including a
symlink), and cleans up its own newly created files on handled write errors.
A process/OS crash may leave an incomplete directory; this is not a
transactional or durable database commit. Verify before use, and use a new
destination rather than overwriting an existing report.

`verify_evaluation_export` checks strict manifest structure, fixed file
whitelist, exact file set, regular file types (no symlink files), byte sizes,
bounded streaming SHA-256 hashes and total size. No arbitrary manifest path
is followed. The manifest does not authenticate the author/evidence, is not
digitally signed, and verification does not re-run algorithms or validate
arbitrary imported result semantics. Export expects trusted immutable
in-process report objects from the evaluator APIs, not user-deserialized
dataclass objects. Do not treat a checksum as proof of data correctness.

## CLI

The CLI builds a queue from an explicit original-span JSON document, loads the
existing independent reference JSON, evaluates and exports. Source span JSON
schema 1 requires exactly `schema_version`, `video_id`,
`tracking_session_id`, and ordered `spans`. Each span has
`tracker_id`, `first`, `last`; endpoints require `frame_index`,
`timestamp` (seconds), `x`, `y` (bottom-centre pixels). Scope is
independent of the reference and checked even for an empty list. Source and
reference JSON inputs are each limited to 16 MiB and reject duplicate keys
and invalid fields. The source digest records ordered semantic endpoint
values, not the raw source file's byte digest. Retain the original source
file and tracking-run metadata separately.

Synthetic demonstration (run from repository root; choose a new directory):

```powershell
python -m scripts.export_reid_evaluation export --reference docs/examples/reid_reference_dataset.example.json --source-spans docs/examples/reid_source_spans.example.json --experiment-id synthetic-example --split development --max-gap 2 --max-distance 20 --comparison-gap 1 --comparison-gap 2 --comparison-distance 5 --comparison-distance 20 --include-diagnostics --output reid_demo_export
python -m scripts.export_reid_evaluation verify --directory reid_demo_export
```

The packaged example in `docs/verification/phase_9_9_7_export_example/`
was generated and validated with this command and contains synthetic data
only. No real-data performance or calibrated threshold is established.
A persisted tracking/review service integration remains a later phase.
No new requirements, model weights, database schema or migrations.
