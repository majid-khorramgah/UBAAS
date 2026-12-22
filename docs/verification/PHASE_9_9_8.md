# Phase 9.9.8 — Re-ID Evaluation Service and Integration verification

Researcher-verified Phase 9.9.7 Windows baseline: 76 dedicated, 328
evaluation-related, 430 combined tests passed. Full suite: **2116 passed,
8 skipped, 0 failed** (2124 collected, 201.44 s). Every skip was explicitly
reported by pytest -rs:

- 7 opt-in real-checkpoint YOLO tests (BoT-SORT, ByteTrack, detection
  persistence, tracking service, video detection pipeline and two YOLO
  integration cases) require UBAAS_YOLO_WEIGHTS.
- 1 opt-in trusted-pretrained OSNet export test requires both
  UBAAS_OSNET_WEIGHTS and UBAAS_OSNET_WEIGHTS_SHA256.

The researcher also verified the nine-payload Phase 9.9.7 example export.

## Actual local results

Linux Python 3.12.16, pytest 9.2.0, existing PyTorch 2.16.0+cpu /
torchvision 0.29.2+cpu environment, temporary isolated PostgreSQL, Qt
offscreen. Existing YOLO checkpoint and example image enabled the seven
real-checkpoint tests locally.

| Test group | Result |
| --- | --- |
| Re-ID evaluation service | 43 passed (4.07 s) |
| Evaluation service + reporting + error analysis + policy + ranking + metrics + reference + persistence + review + candidate generation/batch | 516 passed (7.67 s) |
| Entire suite | 2166 passed, 1 skipped, 1 warning (42.34 s) |
| Alembic upgrade head | succeeded |
| Alembic check | No new upgrade operations detected. |
| Existing Phase 9.9.7 example export verification | succeeded |

The skip was tests/test_reid_osnet_export.py:118 (trusted pretrained
checkpoint and digest not supplied). The existing AnyIO pytest CallSpec2
deprecation is the only reported warning.

Expected Windows collection: 2167 = 2124 + 43. If the eight previous
optional skips remain: **2159 passed, 8 skipped**. Actual machine time
and skips depend on configuration. No new dependencies or migrations.

## Coverage

Real PostgreSQL synthetic source/review round trips, phase 9.8 persisted
batch parity with pure evaluators, all observed spans despite candidate
cap, empty and restricted slices, missing spans, reference scope,
test-split and grid guards, limits, review-decision independence, explicit
SELECT-only statement observation, invalid IDs, completed-run checks,
missing frame and changed endpoint rejection, corrupted candidate and
audit rejection, strict file references, source metadata validation,
JSON/CSV provenance, no-overwrite and legacy standalone export behavior.
No production data is used, and no real-world Re-ID accuracy is claimed.

## Reproduce on Windows

```powershell
python -m pytest tests/test_reid_evaluation_service.py -q
python -m pytest tests/test_reid_evaluation_service.py tests/test_reid_evaluation_reporting.py tests/test_reid_error_analysis.py tests/test_reid_policy_evaluation.py tests/test_reid_ranking_evaluation.py tests/test_reid_evaluation_metrics.py tests/test_reid_evaluation.py tests/test_reid_reference_dataset.py tests/test_reid_persistence.py tests/test_reid_review.py tests/test_reid_candidates.py tests/test_reid_candidate_batch.py -q
python -m pytest tests/ -q -rs
python -m alembic check
python -m scripts.export_reid_evaluation verify --directory docs/verification/phase_9_9_7_export_example
```
