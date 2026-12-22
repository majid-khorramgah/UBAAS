# Phase 9.9.9 — Re-ID Evaluation Acceptance and Phase 9 Verification

## Researcher-confirmed preceding stage

Windows Phase 9.9.8: 43 dedicated tests, 516 combined tests, full suite
**2159 passed, 8 skipped, 0 failed** (2167 collected, 195.16 seconds).
The researcher reported all skip reasons: seven genuine YOLO opt-in cases
required UBAAS_YOLO_WEIGHTS, and one genuine pretrained OSNet export
case required UBAAS_OSNET_WEIGHTS and UBAAS_OSNET_WEIGHTS_SHA256.

## Actual local results

Local isolated Linux / Python 3.12.16 / PyTorch 2.16.0+cpu / torchvision
0.29.2+cpu / pytest 9.2.0, Qt offscreen, isolated temporary PostgreSQL.
The seven YOLO checkpoint tests were enabled using the existing genuine
YOLO checkpoint and local sample. The native OSNet synthetic-contract
fixture was exported and loaded on CPU, but no trusted pretrained OSNet
checkpoint/digest was supplied.

| Test group | Actual result |
| --- | --- |
| Dedicated acceptance tests (3 workflow + 21 evidence verifier) | 24 passed (13.17 s) |
| All tests matching tests/test_reid*.py | 659 passed, 1 skipped (29.06 s) |
| Entire project | 2190 passed, 1 skipped, 1 warning (50.01 s) |
| JUnit acceptance report | software_acceptance: passed |
| Genuine checkpoint gate | pending (7 passed, 1 OSNet opt-in skipped) |
| Research validation | not_assessed |
| Alembic upgrade head | succeeded |
| Alembic check | No new upgrade operations detected. |

The existing AnyIO deprecated pytest CallSpec2 import is the only reported
warning. The local optional skip was previously defined in
tests/test_reid_osnet_export.py:118. No new skip conditions were added.

The generated JSON audit is
[phase_9_9_9_acceptance_report.json](phase_9_9_9_acceptance_report.json).
It records the local JUnit file digest and reported outcomes; the raw
local JUnit XML (containing machine-specific test paths/timings) is not
bundled. Re-run on Windows to produce independent machine-local evidence.

Windows expected collection: **2191 = 2167 + 24**. With the same
eight optional tests disabled, expect **2183 passed, 8 skipped**;
the Re-ID module group expects 659 passed, 1 optional OSNet skipped.
If every genuine checkpoint test is enabled and passes, expect 2191 passed.
Actual machine-specific outcomes must be confirmed.

## Reproduction

```powershell
python -m pytest tests/test_reid_phase_acceptance.py tests/test_reid_acceptance_verifier.py -q
$reidTests = Get-ChildItem tests/test_reid*.py | ForEach-Object { $_.FullName }
python -m pytest @reidTests -q -rs
python -m pytest tests/ -q -rs --junitxml=data/exports/phase_9_9_9_results.xml
python -m scripts.verify_reid_acceptance --junit data/exports/phase_9_9_9_results.xml
python -m alembic check
```

See [REID_PHASE_ACCEPTANCE.md](../REID_PHASE_ACCEPTANCE.md) for opt-in
checkpoint configuration, strict checkpoint gate, workflow evidence,
limitations and phase transition criteria. No claim of production or
scientific Re-ID accuracy; fixed-camera continuity and appearance scores
remain separate. No new runtime dependencies or schema changes.
