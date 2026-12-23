# Phase 11.8 — Trajectory integration tests

Run against a disposable PostgreSQL test database configured using the existing DATABASE_URL. Apply Alembic head 1160a1e00001 first. Existing fixtures create synthetic projects and clean them up; do not run against production research data.

The new cross-service tests cover completed raw tracking evidence → approved stored points → pixel and metric analysis → logical deletion → compensating recovery, raw detection/observation preservation, stale contact review rejection, gap consistency between motion/endpoints/visualisation/calibration, project isolation, rejected recovery, and a real Qt view resolving current and stale point selections. No biometric identity assignment or interpolation is performed.

Run `python -m scripts.verify_trajectory_acceptance --output data/exports/phase_11_8_acceptance` using a new directory each time. The verifier separates the three Qt modules into individual processes, retains logs and JUnit XML, rejects missing suites, skips, failures, empty/malformed reports and native fatal diagnostics even when pytest returns zero. Process isolation is a diagnostic measure, not a fix for Windows COM error 0x8001010d. Inspect logs and investigate any such diagnostic before accepting the phase. The verifier does not certify full application regression or scientific accuracy.

Run full regression separately: `python -m pytest tests/ -q -rs`. Check `python -m alembic check`. No dependency or schema changes.
