# Phase 18.4 — Project Management

## Implemented

Persistent project catalogue with revision-based edit conflicts, non-destructive archive/restore and a project dock for creation, filtering, opening and editing by name. Migration 1840a1e00001.

## Verification executed in isolated Linux environment

Command:

```text
python -m pytest tests/test_phase18_projects.py tests/test_phase18_desktop.py -q
```

Result:

```text
6 passed on isolated PostgreSQL and offscreen Qt.
```

Native Windows execution, full regression, real-model accuracy and scientific validation not certified. Scope is limited to the implemented features above.
