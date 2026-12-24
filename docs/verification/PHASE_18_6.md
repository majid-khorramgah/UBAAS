# Phase 18.6 — Research Scope and Study Configuration

## Implemented

Named project/video display and a persisted researcher identifier validated before research commands. Identity label is not authentication; video frame authority still comes from decoder in 18.8.

## Verification executed in isolated Linux environment

Command:

```text
python -m pytest tests/test_phase18_scope.py -q
```

Result:

```text
1 passed offscreen, including scope reset and reviewer persistence.
```

Native Windows execution, full regression, real-model accuracy and scientific validation not certified. Scope is limited to the implemented features above.
