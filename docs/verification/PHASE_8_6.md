# Phase 8.6 initial verification

User-confirmed phase 8.5 baseline: 1481 passed. Local execution: 19 new unit tests passed; selected comparison, occlusion and performance suite: 52 passed. CLI help successful. New database smoke test could not collect because DATABASE_URL is not configured in this environment. Full suite not run. Expected total after integration: 1501 tests, subject to local verification. No actual benchmark performance numbers claimed.

## Part 2 verification

Windows initial acceptance: 20 focused / 1501 total passing (researcher output).
Local isolated Linux CPU runtime: Python 3.12.16, PostgreSQL 16.2,
torch 2.6.0+cpu, ultralytics 8.4.251, psutil 7.2.2. Real existing YOLO
weights/sample were used for regression; no model, image or database is shipped.

| Command | Observed result |
|---|---|
| python -m alembic upgrade head | success (fresh temporary DB) |
| python -m alembic check | No new upgrade operations detected |
| python -m pytest tests/test_tracking_performance.py tests/test_tracking_performance_profile.py tests/test_tracking_evaluation.py tests/test_tracking_occlusion.py -q | 140 passed, 1 warning in 3.11s (pre-final focused review) |
| python -m pytest tests/test_tracking_performance.py tests/test_tracking_performance_profile.py tests/test_tracking_performance_service.py -q | 50 passed, 1 warning in 5.30s |
| python -m pytest tests/ -q | 1531 passed, 1 warning in 22.20s |
| python -m scripts.benchmark_tracking --help | success |

30 new cases: latency quantile and validation, frame coverage/order, memory
sampler cleanup, CPU/no-CUDA and mocked allocator behavior, schema 2 regression
checks, exact component match versus dense LAP across random shapes, dense
versus sparse full metrics, 3,200 distinct identity pairs (10,240,000 hypothetical
global matrix cells), profiled real tracker/PostgreSQL replay and CLI output
collision handling. CUDA available in this local environment: false. No GPU
hardware measurement or benchmark superiority claim. Warnings concern external
anyio pytest plugin CallSpec2 deprecation; no test failures.

Windows acceptance pending. No real held-out urban data, no hardware benchmark
baseline supplied, and no unlimited streaming guarantee. See TRACKING_PERFORMANCE.md
for remaining resource and instrumentation limits.
