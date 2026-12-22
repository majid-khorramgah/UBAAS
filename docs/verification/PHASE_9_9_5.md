# Phase 9.9.5 — Threshold and Policy Evaluation verification

Researcher baseline on Windows (Phase 9.9.4): **1912 passed** (51 dedicated,
116 evaluation-related and 218 combined).

Local environment: Linux, Python 3.12.16, pytest 9.2.0, PyTorch 2.16.0+cpu,
torchvision 0.29.2+cpu, Qt offscreen and an isolated temporary PostgreSQL
database with the existing migration head. Existing YOLO checkpoint/sample
used for opt-in integration tests; no production database or real OSNet
pretrained weight was accessed.

| Test group | Result |
| --- | --- |
| Policy evaluation | 80 passed |
| Policy + ranking + metrics + evaluation + reference dataset | 196 passed |
| Above + candidate generation, batch, review | 298 passed |
| Full regression | 1991 passed, 1 skipped, 1 warning (257.15 s) |
| Alembic upgrade head | succeeded |
| Alembic check | No new upgrade operations detected. |

The optional pretrained OSNet test was skipped because no trusted weight and
digest were supplied. The warning comes from AnyIO's deprecated pytest
CallSpec2 alias. Expected Windows full-suite total with the previous optional
test enabled: **1992 passed** (1912 + 80), awaiting user confirmation.

Coverage includes exact regeneration at different gap/distance gates,
reference/dataset/scope validation, known-label and unknown-label accounting,
macro versus pooled aggregation, empty/undefined outcomes, budget enforcement,
caps and omitted proposals, deterministic output and fingerprints, immutable
reports, strict cutoff/selection arguments, explicit criteria and infeasible
selection, and rejection of declared test/mixed splits. The source-data
provenance and independence assertions remain the caller's responsibility.

## Reproduction

```powershell
python -m pytest tests/test_reid_policy_evaluation.py -q
python -m pytest tests/test_reid_policy_evaluation.py tests/test_reid_ranking_evaluation.py tests/test_reid_evaluation_metrics.py tests/test_reid_evaluation.py tests/test_reid_reference_dataset.py -q
python -m pytest tests/test_reid_policy_evaluation.py tests/test_reid_ranking_evaluation.py tests/test_reid_evaluation_metrics.py tests/test_reid_evaluation.py tests/test_reid_reference_dataset.py tests/test_reid_candidates.py tests/test_reid_candidate_batch.py tests/test_reid_review.py -q
python -m pytest tests/ -q
```

The generated example JSON contains a synthetic reference, input spans, four
computed policies, trial metrics, budget and fingerprints, and an illustrative
selection. This is not evidence of real-world performance or recommended
thresholds. No new dependencies, model weights, database schema or migrations.
