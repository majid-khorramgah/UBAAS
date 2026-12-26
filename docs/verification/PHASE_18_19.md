# Phase 18.19 — Dynamic manual behaviour annotation

## Implemented

Existing selection and event-editing panels connected to scoped transactional save. Independent unsaved duration drafts survive frame navigation, require fresh explicit identity at the end, and support overlapping behaviour dimensions. Point, duration, participant, notes, confidence and operational evidence are handled by existing contracts. Drafts are process-local; persistent draft recovery and automatic shortcut dispatch remain pending.

## Verification executed in isolated Linux environment

Command:

```text
python -m pytest tests/test_phase18_annotations.py tests/test_phase18_desktop.py -q
```

Result:

```text
5 passed in 1.65s
```

Native Windows execution, full regression, real-model accuracy and scientific validation not certified. Scope is limited to the implemented features above.
