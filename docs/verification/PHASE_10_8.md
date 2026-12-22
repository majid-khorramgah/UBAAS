# Phase 10.8 verification

## Researcher-confirmed baseline

Phase 10.7 Part 5, Windows: 29 dedicated, 448 related, 2711 full tests passed; no failures or skips. Alembic clean, Git clean (2c764de).

## Local execution evidence

Linux Python 3.12.16; isolated PostgreSQL with actual schema migrated to head; genuine YOLO checkpoint enabled. Trusted pretrained OSNet checkpoint was not available locally.

| Suite | Passed | Skipped | Duration |
| --- | ---: | ---: | ---: |
| Phase 10.8 dedicated | 28 | 0 | 4.24 s |
| Related research management, revision and schema suites | 554 | 0 | 17.74 s |
| Full regression | 2738 | 1 | 89.19 s |

No failures or errors. Existing AnyIO pytest plugin deprecation warning. The single skip is tests/test_reid_osnet_export.py:118 (UBAAS_OSNET_WEIGHTS and UBAAS_OSNET_WEIGHTS_SHA256 not configured). No newly skipped tests. Alembic metadata check reports no new upgrade operations; existing head is 1073a1e00001.

## Researcher acceptance commands

Run from E:\UBAAS with the existing virtual environment, test database and genuine checkpoint settings from previous phases.

```powershell
python -m alembic current
python -m alembic check
python -m pytest tests/test_research_track_management_integrity.py -q
python -m pytest tests/test_research_track_management_integrity.py tests/test_unified_revision_service.py tests/test_track_lifecycle_topology_revision.py tests/test_track_assignment_revision_service.py tests/test_track_state_revision_service.py tests/test_revision_service.py tests/test_research_track_states.py tests/test_manual_bounding_box.py tests/test_track_split_merge.py tests/test_track_subject_assignment.py tests/test_research_track_lifecycle.py tests/test_subject_lifecycle.py tests/test_database_integrity.py tests/test_database_schema.py -q
python -m pytest tests/ -q -rs
```

Expected full collection: 2739; all must pass for full checkpoint-inclusive acceptance. No new migration or pip install required. If running against an older schema, use the existing migrations after backing up important data. Tests intentionally create/corrupt isolated fixtures; use the configured test database, not valuable research data. Audit of a real video is optional and read-only; use actual project/video IDs.

Scientific performance and research validation are not established by these software integrity tests.
