# Phase 18.17 — Logical spatial segments and calibration preview

## Implemented

Scoped creation and stale-safe editing of unreferenced logical segments, frame-time capture, and validation of a local independently checked planar calibration specification. Referenced segments cannot be altered by this panel. Polygon editing and persistent calibration history are not implemented.

## Verification executed in isolated Linux environment

Command:

```text
python -m pytest tests/test_phase18_regions.py tests/test_phase18_desktop.py -q
```

Result:

```text
4 passed in 1.44s
```

Native Windows execution, full regression, real-model accuracy and scientific validation not certified. Scope is limited to the implemented features above.
