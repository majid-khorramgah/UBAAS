# Phase 18.16 — Trajectory and endpoint inspection

## Implemented

The desktop can inspect observed centre points and gap-aware endpoint evidence, explicitly store a centre at the displayed frame, move it, delete or restore it using the existing revision-aware trajectory service. Multi-track plot editing and calibrated metric analysis remain outside this increment.

## Verification executed in isolated Linux environment

Command:

```text
python -m pytest tests/test_phase18_trajectories.py tests/test_phase18_desktop.py -q
```

Result:

```text
4 passed in 1.77s
```

Native Windows execution, full regression, real-model accuracy and scientific validation not certified. Scope is limited to the implemented features above.
