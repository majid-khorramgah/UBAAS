# Verification — Phase 10.7 Part 3

Baseline: researcher-confirmed Windows phase 10.7 Part 2 — 2601 passed,
zero failed/skipped; migration 1071a1e00001.

## Actual local results (2026-12-22)

Environment: Linux, Python 3.12.16, real isolated PostgreSQL, genuine local
YOLO checkpoint enabled. Researcher's trusted OSNet source checkpoint and
its SHA-256 were not available in this environment.

| Verification | Result |
| --- | --- |
| Dedicated assignment compensation suite | 64 passed, 2.34 s |
| Related integration/regression suite | 490 passed, 21.90 s |
| Complete project test suite | 2664 passed, 1 skipped, 60.73 s |
| Alembic upgrade from 1071a1e00001 to 1072a1e00001 | Passed |
| Existing assigned Track and original decision preserved after migration | Passed |
| Empty compensation table downgrade/re-upgrade | Passed |
| Undo of predecessor decision after upgrade | Passed |
| Populated compensation journal downgrade rejected | Passed |
| Alembic metadata check, before and after suite | No new upgrade operations detected |

The one existing opt-in skip was
`tests/test_reid_osnet_export.py:118`: set both `UBAAS_OSNET_WEIGHTS` and
`UBAAS_OSNET_WEIGHTS_SHA256` to verify a trusted pretrained checkpoint.
One unrelated existing AnyIO/Pytest compatibility deprecation warning was also
reported. No new test was skipped and no tests failed. An existing assertion
for a deliberately corrupt assignment journal now expects the earlier replay
validation error rather than a later unique-constraint error; the unchanged
database and rollback assertions remain in place.

## Reproduce on the researcher's Windows workstation

After extracting the phase update into the existing accepted 10.7 Part 2
working tree, back up important data and use the existing virtual environment:

```powershell
python -m alembic current
python -m alembic upgrade head
python -m alembic check
python -m pytest tests/test_track_assignment_revision_service.py -q
python -m pytest tests/test_track_assignment_revision_service.py tests/test_track_state_revision_service.py tests/test_revision_service.py tests/test_research_track_states.py tests/test_manual_bounding_box.py tests/test_track_split_merge.py tests/test_track_subject_assignment.py tests/test_research_track_lifecycle.py tests/test_subject_lifecycle.py tests/test_media_repositories.py tests/test_annotation_repositories.py tests/test_annotation_service.py tests/test_database_integrity.py tests/test_database_schema.py tests/test_reid_phase_acceptance.py -q
python -m pytest tests/ -q -rs
```

Expected collection: 2665 tests. With all eight genuine checkpoint cases still
enabled and passing as on the previous researcher run, expected result is 2665
passed and zero skips. This is a target, not a claim of tests executed on
Windows. No requirements changes. Do not downgrade a populated compensation
journal. Research validity on independent urban footage is not assessed by
this suite.
