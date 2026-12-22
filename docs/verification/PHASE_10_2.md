# Phase 10.2 — Research Track Lifecycle verification

## Researcher-confirmed baseline (Phase 10.1)

Windows: 72 dedicated tests passed (18.00 s); initial full suite
2255 passed, 8 known optional skips, 0 failed (191.78 s). The researcher
then configured the real local YOLO checkpoint and compatible OSNet
modern checkpoint plus its SHA-256 and reran the full test suite:

**2263 passed, 0 skipped, 0 failed in 220.25 seconds.**

This confirms all eight previously opt-in genuine checkpoint tests
ran and passed on the researcher's machine. This is user-reported
engineering evidence, not a claim of independent scientific validation
of Re-ID accuracy. The earlier attempted combined command was pasted
twice; no separate Windows combined result was reported, but the full
suite included that coverage.

## Actual local results

Isolated Linux Python 3.12.16 / PyTorch 2.16.0+cpu / pytest 9.2.0,
Qt offscreen and temporary PostgreSQL. The existing genuine YOLO
checkpoint/sample enabled the seven YOLO-related tests. The researcher's
trusted OSNet source checkpoint is not available in this environment.

| Check | Actual result |
| --- | --- |
| Research Track lifecycle | 94 passed (3.32 s) |
| Track/Subject/media/annotation/database/Re-ID phase acceptance | 182 passed (16.97 s) |
| Entire suite | 2356 passed, 1 skipped, 1 warning (49.87 s) |
| Legacy migration fixture preserved | passed |
| Disposable database downgrade/re-upgrade | passed |
| Alembic check | No new upgrade operations detected. |

The sole local skip is the existing pretrained OSNet opt-in case
(tests/test_reid_osnet_export.py:118). The sole warning is the pre-existing
AnyIO pytest CallSpec2 deprecation. No new skip conditions.

Expected Windows collection: **2357 = 2263 + 94**. With all previously
configured genuine checkpoint variables still available, expect
2357 passed, 0 skipped. If a new shell lacks those variables, the
previous eight optional skips can recur (2349 passed, 8 skipped).

## Migration experiment

Seeded the Phase 10.1 schema at revision 1010a1e00001 with an existing
project, research Subject, video, Track with legacy code/range, tracker
name and manual flag, and approved event connected to the Track and
Subject. Upgrade to revision 1020a1e00001 and a downgrade/re-upgrade
on the disposable database both preserved all original evidence and
initialized active revision 1 with null archive metadata. The new index
and check constraints were also verified by SQLAlchemy inspection.

Downgrade discards lifecycle metadata; do not use downgrade to test an
important live database.

## Coverage

Manual unassigned creation; legacy data/source preservation; project/video
scope, case-sensitive codes and duplicates; interval validation including
unknown duration/nonfinite times and zero-length boundaries; ID pagination;
archive/restore, code reservation, state transitions, stale revisions and
no-op edits; DB constraints; all linked-event status containment checks and
rollback; preserved historic event reviews and Subject links; legacy
assignment revision changes; archived Track guards and linked-event checks
in annotation/event paths; referenced/assigned hard-delete guard; legacy
unreferenced deletion; concurrent duplicate creation, concurrent edits and
concurrent Track shrink versus annotation creation. The raw detector/tracker
proposal tables and Re-ID decisions were not modified.

## Reproduction on Windows

Back up any important research database; run tests against the existing
dedicated test database. Keep previously set model environment variables
if all real-checkpoint tests are desired.

```powershell
python -m alembic current
python -m alembic upgrade head
python -m alembic check
python -m pytest tests/test_research_track_lifecycle.py -q
python -m pytest tests/test_research_track_lifecycle.py tests/test_subject_lifecycle.py tests/test_media_repositories.py tests/test_annotation_repositories.py tests/test_annotation_service.py tests/test_database_integrity.py tests/test_database_schema.py tests/test_reid_phase_acceptance.py -q
python -m pytest tests/ -q -rs
```

See [RESEARCH_TRACK_LIFECYCLE.md](../RESEARCH_TRACK_LIFECYCLE.md) for
scope, API and limitations. No new dependencies or model artifacts.
