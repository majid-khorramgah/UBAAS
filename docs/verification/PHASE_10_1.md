# Phase 10.1 — Subject Lifecycle verification

## Researcher-confirmed preceding gate

Windows Phase 9.9.9: 24 dedicated tests passed; all Re-ID modules:
659 passed, 1 trusted pretrained OSNet skip (122.87 s). Full suite:
**2183 passed, 8 skipped, 0 failed** (2191 collected, 205.80 s).
The researcher supplied the acceptance output:

- software_acceptance: passed
- checkpoint_verification: pending (all eight genuine checkpoint cases
  intentionally not enabled: seven YOLO, one OSNet)
- research_validation: not_assessed
- missing_required_tests, nonpassing_workflow_tests, unexpected_skips:
  empty; errors/failures zero
- JUnit SHA-256: 492008997c354496b527a7c1ba3d5ec26399e5465490bffcdef1fa8697e9e982
- Alembic check: No new upgrade operations detected.

The raw researcher JUnit XML is not included; this is the researcher-reported
result. Scientific validation and genuine pretrained OSNet are outstanding.

## Actual local results

Isolated Linux Python 3.12.16 / PyTorch 2.16.0+cpu / pytest 9.2.0,
Qt offscreen, temporary PostgreSQL. Existing genuine YOLO checkpoint and
sample enabled seven previously optional YOLO cases.

| Check | Actual result |
| --- | --- |
| Subject lifecycle | 72 passed (1.90 s) |
| Subject + media/annotation/database + Re-ID phase acceptance regression | 88 passed (14.65 s) |
| Entire suite | 2262 passed, 1 skipped, 1 warning (49.96 s) |
| Existing 9.9.9 schema -> new migration | passed |
| Pre-existing subject and track relationship preservation | passed |
| Disposable database downgrade/re-upgrade with legacy fixture | passed |
| Alembic check | No new upgrade operations detected. |

The sole local skip was the existing trusted pretrained OSNet test
(tests/test_reid_osnet_export.py:118; no trusted source checkpoint/digest).
The sole warning was the existing AnyIO CallSpec2 deprecation. No new
Skip conditions. Expected Windows collection: **2263 = 2191 + 72**.
With the same eight optional skips, expect **2255 passed, 8 skipped**.

The migration experiment seeded a project, subject with a legacy code
and notes, video and linked track under revision 98c0a1e00001. The upgrade
to 1010a1e00001 initialized active revision 1 and null archive fields
while preserving legacy code, notes and track relation. Downgrade/re-upgrade
was performed solely on a disposable database; never downgrade a real
research database to test this feature.

## Coverage

Project-scoped immutable snapshots; old repository defaults and legacy
code preservation; create/edit/list and ID pagination; cross-project denial;
duplicate codes including archived subjects; case-sensitive codes;
nullable and Unicode notes; no-op update; rollback of conflicting rename;
archive/restore and invalid transitions/stale revisions; input/budget
validation; DB check constraints; existing historical event and Track
relationship integrity; new annotations and links blocked for archived
subjects; referenced hard-delete guard; compatibility of unreferenced
legacy delete; concurrent unique create and concurrent edits via
row locking and expected revision. All new tests use real isolated
PostgreSQL without real research videos.

## Reproduction on Windows

Back up an important database before schema migration and run tests
against a dedicated test database.

```powershell
python -m alembic current
python -m alembic upgrade head
python -m alembic check
python -m pytest tests/test_subject_lifecycle.py -q
python -m pytest tests/test_subject_lifecycle.py tests/test_media_repositories.py tests/test_annotation_repositories.py tests/test_annotation_service.py tests/test_database_integrity.py tests/test_database_schema.py tests/test_reid_phase_acceptance.py -q
python -m pytest tests/ -q -rs
```

See [SUBJECT_LIFECYCLE.md](../SUBJECT_LIFECYCLE.md) for service contracts,
legacy compatibility and remaining boundaries. No new dependencies or model
weights. Full identity assignment, lifecycle/revision history and undo/redo
are later Phase 10 stages.
