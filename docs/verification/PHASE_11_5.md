# Phase 11.5 — Verification

Baseline researcher verification (Windows): 50 Phase 11.4 tests, 810
related tests, 2995 full passes, zero skips/failures. Git branch clean at e10e098.

## Commands (PowerShell)

```powershell
python -m alembic current
python -m alembic upgrade head
python -m alembic check
python -m pytest tests/test_trajectory_point_editing.py tests/test_trajectory_point_edit_view.py -q
$trajectoryTests = Get-ChildItem tests/test_trajectory*.py | ForEach-Object { $_.FullName }
python -m pytest @trajectoryTests -q
python -m pytest tests/ -q -rs
```

Local dedicated tests: 30 passed, 1 unrelated AnyIO deprecation warning (2.88 s).
Related trajectory, Track, revision and DB regression: 840 passed (23.69 s).
Real PostgreSQL: fresh upgrade and Alembic schema check clean; upgrade from
1110a1e00001 preserves legacy point without synthetic history, empty journal
downgrade/re-upgrade succeeds, populated journal downgrade rejected with prior
revision and journal preserved. Separate disposable databases were used.

Coverage includes source geometry, manual create/move/delete/restore, immutable
raw sources, current vs stale box evidence, scope, approval, revision conflict,
concurrent writers, inactive/reserved frame and archive, legacy edits, Qt
viewport mapping, ambiguous selection, gap and future-frame exclusion, preview
exclusion, stale selection resolution. This is software verification with
synthetic research data, not empirical pedestrian research validation.

Full local regression: **3024 passed, 1 skipped, 0 failures (80.59 s)**.
The skip is the existing opt-in trusted OSNet checkpoint test, because the local
environment lacks the trusted checkpoint and SHA-256 configuration. YOLO real
checkpoint tests ran. Expected Windows with the previously configured weights:
3025 passed, no skips. Final Alembic schema check clean.
