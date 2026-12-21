# Phase 8.5 initial verification

Local unit and selected regression tests only; PostgreSQL replay and full suite pending.

## Part 2 verification — 2026-12-21

Windows initial acceptance supplied by researcher: 8 / 1461 passing tests.
Local isolated runtime: Python 3.12.16, PostgreSQL 16.2, SQLAlchemy 2.1.10,
psycopg 3.3.10, OpenCV 4.14.0, torch 2.6.0+cpu, ultralytics 8.4.251.
An isolated local database was migrated to head and checked before the full run.

| Command | Observed result |
|---|---|
| python -m alembic upgrade head | success |
| python -m alembic check | No new upgrade operations detected |
| python -m pytest tests/test_tracking_comparison.py tests/test_tracking_comparison_service.py -q | 28 passed, 1 external plugin warning in 5.10s |
| python -m pytest tests/ -q | 1481 passed, 1 external plugin warning in 20.01s |

20 new tests (6 pure/plan and 14 PostgreSQL integration cases) cover actual
both-tracker replay, GMC with generated decoded source video, changed/missing
source video rejection, source/coverage/taxonomy/split validation, grid and
ranking validation, strict plans, and output collision before database writes.
The warning concerns the external anyio pytest plugin's CallSpec2 alias.
An initial full-suite attempt failed because the temporary PostgreSQL process
did not survive across execution sessions; a fresh database started and
tested in one session passed the entire suite. No application fix was
required for that infrastructure failure.

The reconstruction used the supplied Phase 8.3 Full, 8.4, 8.4 Part 2 and 8.5
archives, in order. Existing YOLO sample image and weights were used in the
local regression only. Neither those assets, the generated test video nor
database contents are distributed. No real urban benchmark or independent
test accuracy is claimed; Windows acceptance remains pending.
