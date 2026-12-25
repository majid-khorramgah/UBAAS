# Phase 18.12 — Advanced Canvas Tools and Linked Crop View

## Implemented

Linked magnified crop and pixel width/height/diagonal readout. The auxiliary view follows the same decoded frame and clears on draft change. Independent multi-camera synchronization and calibrated rulers are not supplied.

## Verification executed in isolated Linux environment

Command:

```text
python -m pytest tests/test_phase18_inspector.py tests/test_phase18_boxdraft.py -q
```

Result:

```text
4 passed offscreen.
```

Native Windows execution, full regression, real-model accuracy and scientific validation not certified. Scope is limited to the implemented features above.
