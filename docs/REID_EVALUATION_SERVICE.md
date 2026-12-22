# Phase 9.9.8 — Re-ID Evaluation Service and Integration

## Purpose

Evaluate a persisted Phase 9.8 local continuity proposal batch against an
independently annotated Phase 9.9.2 reference dataset using the existing
9.9.3–9.9.7 evaluators and exporter. Researchers retain sole authority over
identity decisions. This is not an OSNet appearance benchmark, a global
person re-identification evaluator, or an automatic track/subject assignment.

## Flow

```text
Completed detection run + completed tracking run
  -> persisted review batch ID
  -> validate stored candidate fingerprint and audit replay
  -> collect every directly observed person track endpoint in original slice
  -> exact candidate replay under original policy and output cap
  + independently supplied versioned reference and declared split
  -> confusion metrics, original-rank evaluation, miss diagnostics
  -> optional development/validation policy comparison
  -> immutable report with persisted source provenance
  -> optional JSON/CSV export and manifest verification
```

## Python API

Supply an existing review batch ID in the current database and an independent
reference JSON file describing the same video, tracking session and intended
frame slice. The ID below is illustrative, not a sample database record.

```python
from src.database.connection import SessionLocal
from src.services import ReIDEvaluationService
from src.reid import export_evaluation_report, verify_evaluation_export

service = ReIDEvaluationService(SessionLocal)
report = service.evaluate_file(
    batch_id=42,  # Replace with the existing persisted review batch ID
    reference_path="data/datasets/reid_reference.json",
    experiment_id="local-continuity-v1",
    split="development",
    top_ks=(1, 5, 10),
)
print(report.persisted_source)
print(report.metrics)
print(report.ranking)
# Use a new directory whose parent already exists.
manifest = export_evaluation_report(
    report, "reid-evaluation-run-42", include_diagnostics=False
)
assert verify_evaluation_export("reid-evaluation-run-42") == manifest
```

To use a loaded `ReferenceDataset`, call
`service.evaluate(batch_id, dataset, experiment_id=..., split=...)`.
The evaluation builds an in-memory report; it does not persist an evaluation
run, review decisions or model changes. Pass `comparison_policies` and
`max_total_pair_checks` for optional comparisons on development/validation
data. The policy grid must comply with the common-budget rules of Phase
9.9.5. Test evaluation is fixed-policy only. Policy comparisons neither
create nor modify stored batches.

## Consistency and bounds

- The batch is identified by its database primary key, not by a user-supplied
  tracker ID or a reconstruction from only the retained proposals.
- A fresh transaction locks the tracking run then review batch consistent
  with batch creation; it validates the persisted candidate fingerprint and
  replays the audit history. It requires completed detection and tracking
  runs and a valid, complete chronological frame slice. Empty frames count
  toward source coverage.
- A frame budget (default 10,000, configurable to 100,000) and the original
  input-span budget bound collection. Original policy and diagnostic bounds
  remain applicable. The existing evaluator demands exact queue replay,
  including candidate evidence, IDs, ranks and counters, before reporting.
- The database read finishes before metric computation and export. The
  returned report uses immutable detached values. Supported database write
  services treat completed source data as immutable.
- The independent reference scope must match the persisted video/session,
  even for an empty batch. An absent track is an explicit diagnostic
  outcome, not an inferred detection failure or negative label.
- Existing review outcomes do not act as reference labels. Evaluation
  never updates tracks, subjects, review records, model parameters or
  candidate policies; row locks do not imply data modification.

## Provenance and export

The new optional `ResearchEvaluationReport.persisted_source` field records:

| Field | Meaning |
| --- | --- |
| batch_id | Stored review batch ID |
| tracking_run_id, detection_run_id | Completed source run IDs |
| project_id, video_id, tracking_session_id | Database-local source scope |
| first_frame, last_frame, frame_step | Original inclusive frame slice |
| batch_fingerprint | Existing Phase 9.8 SHA-256 of persisted queue evidence |

The existing report additionally records the evaluated source-span digest,
semantic reference digest, reference file hash, version and annotation
source. In persisted evaluations the JSON report includes this provenance
object and the summary CSV includes its fields (scope columns reused).
Standalone reports still omit the object and retain the previous export
schema and bytes. No reviewer identifiers, raw media or embeddings are
added to the export.

## Limits and research safeguards

- Database IDs are local to a database, not globally unique. The reference
  JSON v1 identifies video/session rather than a frame slice; the caller
  must verify slice alignment and annotation independence. Missing spans
  remain valid diagnostics rather than a blanket rejection.
- The Phase 9.8 batch fingerprint is not an original full-observation or
  full-span digest. Current endpoints are re-collected and must reproduce
  the queue exactly; changes to source data that leave every persisted
  candidate and counter unchanged may not be detected. The report's span
  digest identifies the evaluated endpoints, not necessarily the original
  ones. Direct SQL edits bypass supported write services.
- Split declarations, independent ground truth, upstream source integrity,
  reference authenticity, data governance and researcher authorization
  remain caller responsibilities. SHA-256 and the unsigned manifest
  detect byte inconsistencies, not malicious substitution or authenticity.
- Report export continues to require a new directory and explicit opt-in
  for per-pair diagnostics. No research performance on actual pedestrians
  is established by synthetic integration tests.
- No new dependencies, migrations, model weights or automatic assignment.
