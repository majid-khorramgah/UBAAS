# Phase 12.7 verification

Base: Phase 12.6 source tree; local Phase 12.6 baseline 3382 passed, 1
trusted OSNet opt-in skip. Phase 12.6 Windows acceptance not supplied.

Final verification used a disposable PostgreSQL instance, Linux/Python 3.12,
offscreen Qt, local YOLO checkpoint and sample image. No external model
downloads or user database writes.

| Check | Result |
|---|---|
| Dedicated validation + revision suites | 45 passed, 1 upstream warning |
| Combined behaviour/annotation/database tests | 410 passed, 1 upstream warning |
| Full regression | 3427 passed, 1 skipped, 1 upstream warning |
| Alembic upgrade and check before/after regression | Clean |
| Empty downgrade to 1260a1e00001 then upgrade | Passed |
| Nonempty history downgrade refusal | Passed |
| Real pre-migration legacy event preservation and adoption | Passed |
| Two concurrent managed conflicting approvals (separate committed sessions) | One approved; one blocked |

Dedicated coverage includes points and duration boundaries, independent and
duplicate events, shared identities, explicit exclusion, audit metadata,
status transitions, stale tokens, scope, profile/category and member changes,
segment retiming, historical restoration, current training gate, failed
correction rollback, direct managed event/member/journal write rejection,
deferred snapshot integrity, legacy API guard and downgrade refusal.

Full regression skip: `test_reid_osnet_export::test_pretrained_osnet_opt_in`
requires trusted pretrained weights and SHA-256. Other real checkpoint tests
ran. Warning: existing anyio pytest plugin CallSpec2 deprecation.

Windows expected collection: 3428; all may pass with trusted checkpoint
variables configured, but Windows acceptance is pending. Previous native Qt
diagnostic remains open. Software acceptance is not scientific validation.

The managed service is opt-in. Legacy writes and protected track/project
operations have compatibility limitations described in
[the contract](../BEHAVIOUR_VALIDATION_REVISIONS.md).
