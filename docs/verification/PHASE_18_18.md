# Phase 18.18 — Editable desktop ethogram

## Implemented

Integrates versioned project-scoped behaviour creation, editing, archival/reactivation, definition, dimensions, colour and shortcut metadata. SOCIAL and GROUP defaults can be explicitly installed. Actual shortcut dispatch is not implemented here.

## Verification executed in isolated Linux environment

Command:

```text
python -m pytest tests/test_phase18_ethogram.py tests/test_phase18_desktop.py -q
```

Result:

```text
4 passed in 1.45s
```

Native Windows execution, full regression, real-model accuracy and scientific validation not certified. Scope is limited to the implemented features above.
