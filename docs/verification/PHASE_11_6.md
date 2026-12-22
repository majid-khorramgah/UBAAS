# Phase 11.6 — Verification

Researcher Phase 11.5 Windows baseline: 30 dedicated (27.80 s), 286 trajectory
tests (35.90 s), 3025 full passes (328.45 s); clean Git at e2a3d5c.

## Commands (PowerShell)

```powershell
python -m alembic current
python -m alembic upgrade head
python -m alembic check
python -m pytest tests/test_trajectory_revision_service.py -q
$trajectoryTests = Get-ChildItem tests/test_trajectory*.py | ForEach-Object { $_.FullName }
python -m pytest @trajectoryTests -q
python -m pytest tests/ -q -rs
```

Local dedicated: 22 passed (3.33 s).
Related trajectory, Track, revisions, database tests: 862 passed (21.11 s).
Both include one unrelated AnyIO pytest deprecation warning.

Database migration verification in isolated PostgreSQL: upgrade from
1150a1e00001 with existing journal, verify existing record and NULL recovery
target, downgrade/re-upgrade without recovery, reject downgrade after recovery,
verify both records preserved and head/schema check clean. Fresh upgrade and
schema check also clean.

Coverage: history replay, unchanged read-only preview, multi-point atomic
recovery and compensating redo, revision zero, inactive tombstones, prior
deletion, target validation, confirmation and stale-token rejection, legacy
baseline, scope, archive, inconsistent snapshot and missing revision,
historical approved box evidence, competing writers, no-op rejection.
Synthetic software verification, not real-world research validation.

Full local regression: **3046 passed, 1 skipped, 0 failures (86.79 s)**.
The skip is the existing opt-in trusted OSNet checkpoint test; the local
environment lacks the trusted checkpoint and SHA-256 configuration. Expected
Windows with previously enabled checkpoints: 3047 passed. No new skips.

