# Phase 9.9.7 — Evaluation Reporting and Export verification

Researcher baseline on Windows for Phase 9.9.6: **2040 passed, 8 skipped,
0 failed**, 2048 collected (56 dedicated, 252 evaluation-related and 354
combined). The eight skip reasons were not provided; do not infer that all
were model skips. Use pytest -q -rs to list them.

Local environment: isolated Linux, Python 3.12.16, pytest 9.2.0, PyTorch
2.16.0+cpu, torchvision 0.29.2+cpu, Qt offscreen and temporary PostgreSQL,
with the existing trusted YOLO checkpoint/sample for opt-in integration.

| Test group | Actual result |
| --- | --- |
| Reporting and export | 76 passed |
| Above + error analysis + policy + ranking + metrics + evaluation + reference dataset | 328 passed |
| Above + candidate generation, batch, review | 430 passed |
| Entire suite | 2123 passed, 1 skipped, 1 warning (44.85 s) |
| Alembic upgrade head | succeeded |
| Alembic check | No new upgrade operations detected. |
| Generated synthetic bundle verification | succeeded |

The local skip was explicitly reported by pytest -rs for
tests/test_reid_osnet_export.py:118 (no trusted pretrained checkpoint and
digest). The warning is the existing AnyIO pytest CallSpec2 deprecation.
Expected Windows total collection: **2124**, with **2116 passed, 8 skipped**
if the previous eight skips remain, or 2124 passed if every test is enabled.

Coverage includes report/evaluator parity, source and split guards,
immutable deterministic output, summary versus opt-in diagnostics,
standalone multi-video grid, CSV and JSON values, formula-trigger protection,
null handling, byte budgets, no-overwrite, simulated write interruption,
manifest corruption and path traversal rejection, symlink handling, strict
source JSON and export/verification CLI. Existing test behavior is unchanged.
Manifest integrity is not a source authenticity or semantic validation proof.

## Reproduction

```powershell
python -m pytest tests/test_reid_evaluation_reporting.py -q
python -m pytest tests/test_reid_evaluation_reporting.py tests/test_reid_error_analysis.py tests/test_reid_policy_evaluation.py tests/test_reid_ranking_evaluation.py tests/test_reid_evaluation_metrics.py tests/test_reid_evaluation.py tests/test_reid_reference_dataset.py -q
python -m pytest tests/test_reid_evaluation_reporting.py tests/test_reid_error_analysis.py tests/test_reid_policy_evaluation.py tests/test_reid_ranking_evaluation.py tests/test_reid_evaluation_metrics.py tests/test_reid_evaluation.py tests/test_reid_reference_dataset.py tests/test_reid_candidates.py tests/test_reid_candidate_batch.py tests/test_reid_review.py -q
python -m pytest tests/ -q -rs
python -m scripts.export_reid_evaluation verify --directory docs/verification/phase_9_9_7_export_example
```

The packaged bundle was generated using the CLI with the synthetic input
documents in docs/examples and verified by the implementation. Its detailed
pair rows are synthetic, explicitly opted in; no claim of real-world
evaluation accuracy or universal policy thresholds. No new requirements,
database schema, migrations or model weights.
