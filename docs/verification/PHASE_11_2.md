# Phase 11.2 verification — Centre-Point and Direction Calculation

## Confirmed predecessor

Phase 11.1 on Windows: 68 dedicated tests (19.27 s), 622 combined (102.78 s), 2807 passed, zero skipped or failed in full regression (291.81 s). Alembic check clean and Git working tree clean (commit 266bee6).

## Local execution

Linux Python 3.12.16; isolated actual PostgreSQL, genuine YOLO weights enabled. Trusted pretrained OSNet checkpoint unavailable locally.

| Suite | Passed | Skipped | Duration |
| --- | ---: | ---: | ---: |
| Dedicated calculations and service | 75 | 0 | 2.31 s |
| Related trajectory, Track, revision and schema suites | 697 | 0 | 20.82 s |
| Full regression | 2881 | 1 | 71.04 s |

Zero failures/errors. Sole skip: pre-existing trusted OSNet checkpoint opt-in at tests/test_reid_osnet_export.py:118. No new skips.

One existing unrelated AnyIO pytest plugin deprecation warning. Alembic metadata matches the existing schema, head 1110a1e00001.

## Researcher acceptance

From E:\UBAAS using the existing virtual environment, test database and genuine checkpoint settings:

```powershell
python -m alembic current
python -m alembic check
python -m pytest tests/test_trajectory_calculations.py tests/test_trajectory_calculation_service.py -q
python -m pytest tests/test_trajectory_calculations.py tests/test_trajectory_calculation_service.py tests/test_trajectory_models.py tests/test_research_track_management_integrity.py tests/test_unified_revision_service.py tests/test_track_lifecycle_topology_revision.py tests/test_track_assignment_revision_service.py tests/test_track_state_revision_service.py tests/test_revision_service.py tests/test_research_track_states.py tests/test_manual_bounding_box.py tests/test_track_split_merge.py tests/test_track_subject_assignment.py tests/test_research_track_lifecycle.py tests/test_subject_lifecycle.py tests/test_database_integrity.py tests/test_database_schema.py -q
python -m pytest tests/ -q -rs
```

Expected full collection: 2882 tests. Tests use synthetic records in an isolated test database. No migration or pip install required. Software verification is not a scientific validation of real-world motion, calibration or identity association.
