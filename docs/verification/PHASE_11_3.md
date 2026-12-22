# Phase 11.3 verification — Entry and Exit Points

## Confirmed predecessor

Phase 11.2 on Windows: 75 dedicated tests (24.05 s), 697 combined tests (121.74 s), **2882 passed, 0 skipped, 0 failed (314.52 s)** full regression. Alembic check clean; Git working tree clean (commit 1055e0e).

## Local execution

Linux Python 3.12.16; isolated actual PostgreSQL; genuine YOLO weights enabled; trusted pretrained OSNet checkpoint unavailable locally.

| Suite | Passed | Skipped | Duration |
| --- | ---: | ---: | ---: |
| Dedicated endpoints and endpoint service | 63 | 0 | 2.24 s |
| Related trajectory, Track, revision and schema | 760 | 0 | 19.68 s |
| Full regression | 2944 | 1 | 74.38 s |

Zero failures/errors. Sole skip: pre-existing trusted OSNet checkpoint opt-in at tests/test_reid_osnet_export.py:118. One unrelated AnyIO pytest plugin deprecation warning. Alembic check clean before and after the regression.

No new dependencies, migration or checkpoint. Alembic metadata matches schema, head 1110a1e00001.

## Researcher acceptance

From E:\UBAAS using the existing virtual environment, test database and genuine checkpoint settings:

```powershell
python -m alembic current
python -m alembic check
python -m pytest tests/test_trajectory_endpoints.py tests/test_trajectory_endpoint_service.py -q
python -m pytest tests/test_trajectory_endpoints.py tests/test_trajectory_endpoint_service.py tests/test_trajectory_calculations.py tests/test_trajectory_calculation_service.py tests/test_trajectory_models.py tests/test_research_track_management_integrity.py tests/test_unified_revision_service.py tests/test_track_lifecycle_topology_revision.py tests/test_track_assignment_revision_service.py tests/test_track_state_revision_service.py tests/test_revision_service.py tests/test_research_track_states.py tests/test_manual_bounding_box.py tests/test_track_split_merge.py tests/test_track_subject_assignment.py tests/test_research_track_lifecycle.py tests/test_subject_lifecycle.py tests/test_database_integrity.py tests/test_database_schema.py -q
python -m pytest tests/ -q -rs
```

Expected full collection: 2945 tests. Tests use synthetic records in an isolated test database. Software verification is not scientific validation of physical crossings, entrances, exits or source identity.
