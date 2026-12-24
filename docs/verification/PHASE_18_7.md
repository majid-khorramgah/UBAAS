# Phase 18.7 — Project Explorer and Research Data Browser

## Implemented

Scoped, searchable read-only tree for subjects, versioned ethogram names, tracks, events and segments. Controls refresh explicitly and cap each group at 1,000 records. Scope or research changes clear obsolete entries.

## Verification executed in isolated Linux environment

Command:

```text
python -m pytest tests/test_phase18_browser.py -q
```

Result:

```text
1 passed against isolated PostgreSQL, including cross-project exclusion.
```

Native Windows execution, full regression, real-model accuracy and scientific validation not certified. Scope is limited to the implemented features above.
