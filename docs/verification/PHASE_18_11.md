# Phase 18.11 — Overlay and Visualization

## Implemented

Togglable observed research boxes, stable track colours/labels and recent observed centre paths. Missing frames break paths rather than creating implied positions. Overlays read scoped active PostgreSQL geometry and remain independent of rectangle drafts.

## Verification executed in isolated Linux environment

Command:

```text
python -m pytest tests/test_phase18_overlays.py -q
```

Result:

```text
1 passed on real database, exact frame and cross-project exclusions.
```

Native Windows execution, full regression, real-model accuracy and scientific validation not certified. Scope is limited to the implemented features above.
