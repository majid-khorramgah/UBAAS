# Phase 12.8 verification

Baseline: Phase 12.7 source tree; last local full regression 3427 passed,
one trusted OSNet opt-in skip. Windows Phase 12.7 acceptance not supplied.

Environment: disposable PostgreSQL, Linux/Python 3.12, offscreen Qt for
full regression; local YOLO checkpoint and sample. The eight cross-service
workflow tests themselves require only PostgreSQL. All test annotations are
synthetic, and the new integration scenarios roll back their writes.

| Check | Result |
| --- | --- |
| New end-to-end scenarios | 8 passed |
| Acceptance verifier unit tests | 18 passed |
| Combined new tests | 26 passed, 1 upstream warning (3.09 s) |
| Phase 12 acceptance runner | 418 passed, zero skipped/failed/errors, 1 upstream warning (8.50 s) |
| Required workflow/module coverage | All 8 workflows and 20 modules present |
| Native diagnostics in phase acceptance | None detected |
| Alembic upgrade and initial check | Clean at 1270a1e00001 |

Local machine-readable evidence:
[acceptance report](phase_12_8_acceptance_report.json) and
[JUnit](phase_12_8_acceptance_junit.xml). The report's SHA-256 refers to
the unmodified included JUnit bytes. The local report is not a signature
or a substitute for re-running the tests on Windows.

The one existing upstream warning is the anyio pytest plugin CallSpec2
deprecation. This phase tests software contracts, not actual urban
behaviour classification accuracy or research validity. Manual GUI workflows
are not in this phase; revision protection remains opt-in for managed
events. No dependency or migration changes.

## Full regression and final engineering acceptance

- Full regression: **3453 passed, 1 skipped, 1 warning in 103.37 s**.
- Optional skip: `test_reid_osnet_export::test_pretrained_osnet_opt_in`,
  because trusted pretrained OSNet checkpoint variables were not supplied.
- All other tests, including the configured local YOLO checkpoint tests,
  passed. The post-regression Alembic check reported no new upgrade operations.
- Windows expected collection: 3454; local software acceptance passed,
  Windows acceptance pending. Scientific research validation: not assessed.
- Next: Phase 13.1 — Subject and track selection (Manual Annotation Tools).
