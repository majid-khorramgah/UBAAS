# Phase 10.3 — Track-to-Subject Assignment and Detachment verification

## Researcher-confirmed baseline (Phase 10.2)

Windows: 94 dedicated tests passed in 26.34 s; 182 combined tests passed in
72.90 s; **2357 passed, 0 skipped, 0 failed in 236.38 s** in the complete
suite with all genuine optional checkpoint integrations enabled.
This is user-reported engineering verification, not scientific accuracy
validation on an independent labelled pedestrian dataset.

## Local verification

Isolated Linux Python 3.12.16 / PyTorch 2.16.0+cpu / pytest 9.2.0 with
temporary PostgreSQL and offscreen Qt. Seven genuine YOLO opt-in tests
ran using the existing checkpoint/sample. The researcher's trusted
pretrained OSNet checkpoint was not available locally.

| Check | Actual result |
| --- | --- |
| Track/Subject assignment | 75 passed (2.68 s) |
| Assignment, Track/Subject lifecycle, media, annotation, database, Re-ID acceptance | 257 passed (19.75 s) |
| Entire project | 2431 passed, 1 skipped, 1 warning (57.79 s) |
| Existing Track/Subject/event fixture preserved | passed |
| Disposable database downgrade/re-upgrade | passed |
| Alembic check | No new upgrade operations detected. |

In all three local suites the warning is the pre-existing AnyIO pytest
CallSpec2 deprecation. The full suite's one skip is the existing genuine
pretrained OSNet opt-in test (UBAAS_OSNET_WEIGHTS plus SHA-256).
No new skip conditions were introduced.

Expected Windows collection: **2432 = 2357 + 75**. With the previous
real checkpoint environment variables still configured and passing,
expect 2432 passed, no skips. If all opt-ins are disabled in a new
PowerShell session, the earlier eight known skips can recur
(2424 passed, 8 skipped).

## Migration verification

Upgraded a temporary PostgreSQL database to Phase 10.2, inserted a
project, legacy-code Subject, video, existing assigned Track and approved
linked event. After upgrading to 1030a1e00001, verified the original
identity relationships, ranges, tracker metadata, lifecycle state,
revision and approval status were preserved and the new journal was
empty (no fake backfill). Seeded a separate synthetic revision-2 Track
and decision, downgraded to 1020a1e00001, verified the journal was removed
and the current link/revision of that Track survived, then re-upgraded
and verified the original fixture and empty journal again. All this was
done on an isolated database, not the researcher's database.

Downgrade discards journal history. Back up important databases and do
not run the downgrade experiment on live data.

## Coverage

Explicit assign/reassign/detach, scope, immutable approval snapshots,
history pagination and revision gaps, actor/reason and strict confirmation
validation, input boundaries, stale edits and expected links, archived
subjects and tracks, multiple tracks per subject, preserved null/explicit
historical annotations and all approval states, inferred subject on new
annotations, event/legacy repository consistency, preservation of old
links without invented approval history, legacy deletion guards,
project deletion cascade, database journal constraints, journal insertion
rollback, revision limit and concurrent conflicting assignments or
event creation/subject edits.

The reviewer ID is caller-supplied, not an authenticated user identity;
the journal is append-only at the service layer, not protected from
database-owner actions. No automatic identity assignment, tracker
proposal mutation, model or requirement changes.

## Windows reproduction

Follow the commands in docs/TRACK_SUBJECT_ASSIGNMENT.md. Ensure the dedicated
test database is migrated to head first. If genuine checkpoint tests are
skipped, verify the existing local environment variables; do not disable
tests to force a green result.
