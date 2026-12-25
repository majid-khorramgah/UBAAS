# Phase 18.13 — Interactive Subject Management

## Implemented

Subject dock reuses SubjectService and AnnotationSelectionService for create, edit, archive, restore, explicit current-frame selection and clearing identity. Researcher-controlled identity remains distinct from algorithm detections.

## Verification executed in isolated Linux environment

Command:

```text
python -m pytest tests/test_phase18_subjects.py -q
```

Result:

```text
1 passed on isolated PostgreSQL and offscreen Qt.
```

Native Windows execution, full regression, real-model accuracy and scientific validation not certified. Scope is limited to the implemented features above.
