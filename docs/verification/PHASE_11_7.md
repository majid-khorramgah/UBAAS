# Phase 11.7 — Verification

Windows baseline confirmed by researcher: Phase 11.6 had 22 dedicated tests
(49.70 s), 308 trajectory tests (69.34 s), 3047 full passes (335.16 s), clean
Git at ec65619.

```powershell
python -m scripts.validate_trajectory_calibration --calibration docs/examples/trajectory_calibration.example.json
python -m pytest tests/test_trajectory_calibration.py tests/test_trajectory_calibrated_movement_service.py -q
$trajectoryTests = Get-ChildItem tests/test_trajectory*.py | ForEach-Object { $_.FullName }
python -m pytest @trajectoryTests -q
python -m pytest tests/ -q -rs
python -m alembic check
```

Local dedicated: 45 passed (3.16 s). Synthetic CLI example validated
(check RMSE approximately 5.08e-15 m; floating-point roundoff, not empirical
measurement accuracy). Fresh schema check clean; no migration required.

Coverage: affine and non-affine projective maps, signed metric coordinates,
degenerate and horizon-crossing rejection, independent check validation,
input schema/fingerprint, metric distance/speed, original pixel preservation,
gap/interval/region exclusions, missing contacts, stationary direction,
scope and stale-review rejection, bottom-centre proposals requiring explicit
approval, and database read-only behavior. Synthetic fixture validation only;
survey and independently validate each real video calibration.

Combined regression: 907 passed (30.09 s). Full local regression:
**3091 passed, 1 skipped, 0 failures (87.98 s)**. Existing optional OSNet
trusted-checkpoint skip due to missing local checkpoint/SHA-256 configuration;
YOLO real checkpoint tests ran. Expected Windows with configured weights:
3092 passed. One unrelated AnyIO pytest deprecation warning. The post-suite
Alembic schema check reported no new upgrade operations.
