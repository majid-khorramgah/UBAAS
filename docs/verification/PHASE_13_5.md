# Phase 13.5 — Software verification

Date: 2026-12-23. Local Linux, Python 3.12, real isolated PostgreSQL,
offscreen PySide6. The existing YOLO checkpoint was enabled. The trusted
pretrained OSNet opt-in checkpoint was not supplied in this environment.

| Suite | Passed | Skipped | Time (s) |
| --- | ---: | ---: | ---: |
| Focused manual annotation (13.1–13.5) | 176 | 0 | 5.45 |
| Related behaviour/revision/identity suites | 452 | 0 | 13.62 |
| Full regression | 3629 | 1 | 83.01 |

42 new tests collected (26 domain, 11 PostgreSQL, 5 Qt).
The full regression collected 3630 cases with zero failures/errors.
One existing anyio pytest plugin deprecation warning (CallSpec2)
was reported; this is not a new phase failure.

Coverage includes explicit keep/set/clear, invalid inputs, zero vs missing,
filter boundaries, actor/reason, no-op/stale/scope rejection, pending
corrections, shared-event provenance, historical category preservation,
legacy long-note retention and clear, transaction rollback, and Qt draft
interaction. Visual layout was inspected using an offscreen screenshot.

The database was migrated to the existing head `1270a1e00001` and
`alembic check` returned "No new upgrade operations detected" before
and after full regression. Requirements and migration files are unchanged.

Run on the target Windows installation:

```powershell
python -m pytest tests/test_event_metadata.py -q
python -m pytest tests/test_event_metadata.py tests/test_batch_annotation.py tests/test_timeline_operations.py tests/test_manual_event_editing.py tests/test_annotation_selection.py tests/test_annotation_selection_service.py tests/test_annotation_selection_view.py -q
python -m pytest tests/test_event_metadata.py tests/test_batch_annotation.py tests/test_timeline_operations.py tests/test_manual_event_editing.py tests/test_annotation_selection.py tests/test_annotation_selection_service.py tests/test_annotation_selection_view.py tests/test_behaviour_annotation_integration.py tests/test_behaviour_revision_service.py tests/test_track_subject_assignment.py tests/test_research_track_lifecycle.py tests/test_subject_lifecycle.py -q
python -m pytest tests/ -q -rs
python -m alembic current
python -m alembic check
```

Expected collection: 3630, with all passing if existing real checkpoint
tests are enabled and valid. Windows acceptance is pending, not claimed.
The single local skip is `test_reid_osnet_export::test_pretrained_osnet_opt_in`
(UBAAS_OSNET_WEIGHTS and UBAAS_OSNET_WEIGHTS_SHA256 not configured).

Local software acceptance passed. Scientific/research validation is not assessed.
No new model or confidence calibration is implied. Complete desktop
integration, explicit approval, and integrated undo/redo remain future work.
