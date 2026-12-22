# Phase 10.4 — Track Split and Approved Merge verification

## Researcher-confirmed Phase 10.3 baseline

On Windows, migration 1020a1e00001 → 1030a1e00001 ran successfully
and Alembic check found no new upgrade operations. Dedicated tests:
75 passed in 36.66 s. Combined tests: 257 passed in 150.77 s. Full
suite: **2432 passed, 0 skipped, 0 failed in 236.85 s**.
All eight genuine optional checkpoint tests were enabled and passed
on the researcher's machine. This is engineering test evidence
reported by the researcher, not scientific validation on a labelled
independent pedestrian dataset.

## Actual local verification

Isolated Linux Python 3.12.16 / PyTorch 2.16.0+cpu / pytest 9.2.0,
temporary PostgreSQL, offscreen Qt and existing genuine YOLO checkpoint/sample.

| Check | Actual outcome |
| --- | --- |
| Research Track split/merge | 101 passed (4.14 s) |
| Split/merge, assignment, lifecycle, annotation, media, database, Re-ID acceptance | 358 passed (25.30 s) |
| Entire project | 2532 passed, 1 skipped, 1 warning (64.63 s) |
| Existing Track/Subject/event and Phase 10.3 journal preservation | passed |
| Disposable database downgrade/re-upgrade | passed |
| Alembic check | No new upgrade operations detected. |

The only warning in all three local suites was the existing AnyIO pytest
CallSpec2 deprecation. The sole full-suite skip was the existing genuine
pretrained OSNet opt-in (the researcher's trusted source checkpoint and
SHA-256 are unavailable here). All seven genuine YOLO cases ran locally.
No new skip conditions were added.

Expected Windows collection: **2533 = 2432 + 101**. With the same genuine
checkpoint environment variables retained, expect 2533 passed, 0 skipped.
If all prior opt-ins are disabled, 2525 passed and eight known skips
can recur.

## Migration experiment

On a temporary PostgreSQL database upgraded first to 1030a1e00001,
seeded a legacy-code Subject, Track and approved linked event plus a
separate revision-2 assigned Track with an assignment journal entry.
Upgraded to 1040a1e00001; verified the old data and assignment entry were
preserved and both topology tables empty. Executed a real split service
operation with an existing event and confirmed one event move. Downgraded
to 1030a1e00001 on this disposable database only. SQL checks confirmed
both topology tables removed while the resulting archived source,
replacement Tracks and moved event remained. Re-upgrade preserved the
original legacy fixture/assignment journal and recreated empty topology
tables. Finally verified Alembic model/schema agreement.

Downgrade discards the new history and consumes-source restoration guard
provenance without undoing the data changes. It is not a recovery procedure
for a real research database.

## Coverage

Strict researcher confirmation, pseudonym/reason validation, numeric and
scope validation, finite known-duration source intervals, strict split
boundaries, touching/disjoint merge and explicit gap budget, different or
mixed assigned/unassigned Subjects, archived and stale source/Subject
rejection, reserved codes, source revision limit, non-destructive archival
and metadata retention, inherited identity and explicit reassignment,
left/right/point event transfer, all prior event review statuses, crossing
event atomic rejection, conflicting labels and malformed legacy events,
bounded moves, unchanged event data other than Track link and normal
update timestamp, chained split/merge history, pagination and scope,
legacy deletion/restore guards, project cascade, DB checks, journal
uniqueness and simulated transaction failure rollback, concurrent edits
including reversed-order merge and crossing event creation/time changes.

The journal captures topology operations and event-link moves only, not
authenticated reviewer identity or arbitrary SQL/admin actions. Undo/redo,
frame geometry edits, overlap resolution and genuine scientific validation
are later work. No model, requirement or prior migration changes.

## Windows

Use the commands in docs/TRACK_SPLIT_MERGE.md. Back up important
databases and migrate the dedicated test database to head before testing.
