# Verification — Phase 18.0

- base archive comment: f124a785fa63185f49086b846ace9335a0229973
- implementation: pure workspace controller and existing selection integration
- new dependency: none
- migration: none; user-reported base head/current 1270a1e00001
- research validation: not assessed

## Executed on a fresh extracted base plus this stage

Python 3.12 (Linux execution environment):
```
python -m unittest discover -s tests -p test_phase18_workspace.py -q
Ran 39 tests
OK
```

`python -m scripts.demo_phase18_workspace` exited 0; synthetic selection S08/T09,
frame 40 at 1.6 seconds in semi-automatic mode; stale result and stale editor
both rejected. No media or database access.

Coverage includes missing/invalid scope, wrong project/video, failed open/decode,
out-of-order/replayed/cross-controller requests, exact frame bounds, optimistic
context, selections (assigned/unassigned track and multi-subject), mode changes,
independent sequential/concurrent behaviours using existing temporal and ethogram
contracts, and no implication of AI approval.

## Windows acceptance (user)

Run only:
```powershell
python -m unittest discover -s tests -p test_phase18_workspace.py -v
python -m scripts.demo_phase18_workspace
# Or the same targeted tests using the installed pytest:
python -m pytest tests/test_phase18_workspace.py -q -rs -W error::FutureWarning
git diff --stat
git status
```

Expected 39 passing workspace tests; no new DB rows. Full regression deliberately
not run: base has no fail-closed DB/storage separation, and full environment
dependencies are unavailable in the Linux executor. Native Qt and real
YOLO/OSNet/Pose tests are not part of this phase. The old Windows COM diagnostic
is not fixed or hidden by this package. The 4297 previously reported suite
passes are user-reported history, not a current regression measurement.

Next release gate: Phase 18.1 isolation, targeted guard tests, then full regression
against the verified separate test environment. Do not test by altering the
production schema or truncating data.
