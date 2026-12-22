# Phase 11.1 verification — Trajectory Data Models

## Confirmed predecessor

Phase 10.8 on Windows: 28 dedicated tests (26.12 s), 554 combined tests (91.70 s), **2739 passed, 0 skipped, 0 failed (299.34 s)** in the entire suite. Alembic check clean, working tree clean (commit a886c4f).

## Local execution

Linux Python 3.12.16; isolated real PostgreSQL database, genuine YOLO checkpoint enabled. Trusted pretrained OSNet checkpoint unavailable locally.

| Suite | Passed | Skipped | Duration |
| --- | ---: | ---: | ---: |
| Dedicated trajectory models | 68 | 0 | 3.10 s |
| Related research Track and schema tests | 622 | 0 | 26.32 s |
| Full regression | 2806 | 1 | 82.19 s |

Zero failures/errors. The only skip is the existing trusted pretrained OSNet checkpoint opt-in (tests/test_reid_osnet_export.py:118). One unrelated AnyIO pytest plugin deprecation warning.

Migration checks on a second disposable PostgreSQL database: predecessor upgrade, preservation of a legacy Track without backfill, empty downgrade/re-upgrade, refusal of populated downgrade and preservation of its stored point, and Alembic metadata consistency all passed. New revision: 1110a1e00001.

## Researcher acceptance

In the existing Windows virtual environment, back up important data and apply the new schema migration. Use the existing test database and genuine model weight settings; tests create synthetic data.

```powershell
python -m alembic current
python -m alembic upgrade head
python -m alembic check
python -m pytest tests/test_trajectory_models.py -q
python -m pytest tests/test_trajectory_models.py tests/test_research_track_management_integrity.py tests/test_unified_revision_service.py tests/test_track_lifecycle_topology_revision.py tests/test_track_assignment_revision_service.py tests/test_track_state_revision_service.py tests/test_revision_service.py tests/test_research_track_states.py tests/test_manual_bounding_box.py tests/test_track_split_merge.py tests/test_track_subject_assignment.py tests/test_research_track_lifecycle.py tests/test_subject_lifecycle.py tests/test_database_integrity.py tests/test_database_schema.py -q
python -m pytest tests/ -q -rs
```

Expected full collection: 2807 tests. Model-level and cross-domain guard tests are software verification, not scientific validation. No dependency or model changes.
