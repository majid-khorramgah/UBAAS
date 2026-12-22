# Phase 9.9.4 — Candidate Ranking Evaluation verification

Baseline: user-reported Windows Phase 9.9.3 regression **1861 passed**.

## Local verification (2026-12-22)

Environment: isolated Linux, Python 3.12.16, pytest 9.2.0, PyTorch
2.16.0+cpu, torchvision 0.29.2+cpu, temporary PostgreSQL database,
Qt offscreen and existing trusted YOLO checkpoint/sample.
No production or researcher database was accessed.

| Test group | Actual result |
| --- | --- |
| Ranking tests | 51 passed |
| Ranking + metrics + evaluation + reference dataset | 116 passed |
| Above + candidate generation, batch, review | 218 passed |
| Entire suite | 1911 passed, 1 skipped, 1 warning (39.59 s) |
| Alembic upgrade head | succeeded |
| Alembic check | No new upgrade operations detected. |

The optional real pretrained OSNet checkpoint test was skipped because
the required trusted checkpoint/digest was not supplied in this environment.
The warning comes from AnyIO's deprecated pytest CallSpec2 alias; no new
ranking warning was reported. With the same tests enabled as the user's
1861 baseline, expected Windows total is 1912, pending user verification.

Coverage includes exact prefix calculations, original unknown ranks, short
queues, capped batches, missed positive references, null denominators,
reference/explicit scope, empty cases, protocol/ID/rank/status/counter
tampering, directed pairs, strict cutoffs, deterministic immutable results,
JSON serialization and compatibility with existing confusion counts and
metrics. The generated JSON example records a synthetic calculation only.

## Reproduction

```powershell
python -m pytest tests/test_reid_ranking_evaluation.py -q
python -m pytest tests/test_reid_ranking_evaluation.py tests/test_reid_evaluation_metrics.py tests/test_reid_evaluation.py tests/test_reid_reference_dataset.py -q
python -m pytest tests/test_reid_ranking_evaluation.py tests/test_reid_evaluation_metrics.py tests/test_reid_evaluation.py tests/test_reid_reference_dataset.py tests/test_reid_candidates.py tests/test_reid_candidate_batch.py tests/test_reid_review.py -q
python -m pytest tests/ -q
```

No new dependency, migration, model weights or change to database schema.
Prior README, CHANGELOG, DEVELOPMENT_LOG, REID_EVALUATION and package export
contents retained as exact byte prefixes. No claim of real-world accuracy.
