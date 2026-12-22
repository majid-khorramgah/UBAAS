# Phase 11.4 verification — Single and Multiple Trajectory Visualisation

## Confirmed predecessor

Phase 11.3 on Windows: 63 dedicated tests (15.91 s), 760 combined (99.29 s), **2945 passed, 0 skipped, 0 failed (341.40 s)** full regression; Alembic clean, Git clean (485ae3e).

## Local execution

Linux Python 3.12.16; isolated actual PostgreSQL; PySide6 offscreen widget rendering; genuine YOLO checkpoint enabled, trusted pretrained OSNet checkpoint unavailable locally.

| Suite | Passed | Skipped | Duration |
| --- | ---: | ---: | ---: |
| Dedicated visualization model, service and Qt widget | 50 | 0 | 2.81 s |
| Related trajectory, Track, revision and schema | 810 | 0 | 20.21 s |
| Full regression | 2994 | 1 | 80.80 s |

Zero failures/errors. Sole skip: pre-existing trusted OSNet checkpoint opt-in at tests/test_reid_osnet_export.py:118. One unrelated AnyIO pytest plugin deprecation warning.

Static and frame-background demo overlays rendered with the real widget and visually inspected. No new dependencies, migrations or checkpoint changes; head 1110a1e00001.

## Researcher acceptance

From E:\UBAAS using the existing virtual environment, test database and genuine checkpoint settings:

```powershell
python -m alembic current
python -m alembic check
python -m pytest tests/test_trajectory_visualisation.py tests/test_trajectory_visualisation_service.py tests/test_trajectory_view.py -q
python -m pytest tests/test_trajectory_visualisation.py tests/test_trajectory_visualisation_service.py tests/test_trajectory_view.py tests/test_trajectory_endpoints.py tests/test_trajectory_endpoint_service.py tests/test_trajectory_calculations.py tests/test_trajectory_calculation_service.py tests/test_trajectory_models.py tests/test_research_track_management_integrity.py tests/test_unified_revision_service.py tests/test_track_lifecycle_topology_revision.py tests/test_track_assignment_revision_service.py tests/test_track_state_revision_service.py tests/test_revision_service.py tests/test_research_track_states.py tests/test_manual_bounding_box.py tests/test_track_split_merge.py tests/test_track_subject_assignment.py tests/test_research_track_lifecycle.py tests/test_subject_lifecycle.py tests/test_database_integrity.py tests/test_database_schema.py -q
python -m pytest tests/ -q -rs
python -m scripts.demo_trajectory_visualisation
```

Expected full collection: 2995 tests. The last command opens a standalone interactive synthetic-data demo; close its window when done. Tests use synthetic records in an isolated test database. Software verification is not a scientific validation or performance benchmark at full scene capacity.
