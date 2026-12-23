# Phase 12.6 verification — Segment Association

## Baseline

User-reported Windows Phase 12.5: 87 focused, 295 combined and 3313 full tests
passed, no skips. Migration 1250a1e00001 and clean Alembic check. Git clean at
bce4bd8. The native Windows diagnostic 0x8001010d still appeared during the
previous regression; this separate native issue has not been resolved here.

## Local engineering verification

Linux, Python 3.12, real PostgreSQL, PyTorch CPU, offscreen Qt, local YOLO
checkpoint and sample image. Fresh schema upgraded to 1260a1e00001; empty
downgrade to 1250a1e00001 and re-upgrade succeeded. Both Alembic checks
(pre/post regression) reported "No new upgrade operations detected".

| Suite | Result |
| --- | --- |
| Segment contracts and database/service integration | 70 passed, 1 warning (2.38 s) |
| Segment/operational/behaviour/subject/database regression | 365 passed, 1 warning (5.05 s) |
| Full suite | 3382 passed, 1 skipped, 1 warning (83.76 s) |

The single skip is the opt-in trusted OSNet pretrained checkpoint
(`UBAAS_OSNET_WEIGHTS` and `UBAAS_OSNET_WEIGHTS_SHA256` not configured locally).
Real YOLO opt-in tests ran. The warning originates in the upstream anyio pytest
plugin (CallSpec2 deprecation). Windows Phase 12.6 acceptance is pending;
expected collection is 3383 tests, all expected to pass if existing genuine
checkpoint tests are enabled and pass.

The dedicated tests cover automatic/explicit association, point boundaries,
ambiguity, cross-boundary events, missing candidates, opt-out, invalid windows,
scope, ordinary/shared events, operational evidence preservation, query ordering,
pending reassignment/detachment, reviewed link protection, stable location
snapshot, catalogue edits/deletion, database guards, parent cascade and committed
round trips. Populated downgrade refusal is also explicitly tested.

Additional isolated PostgreSQL smoke checks (not counted as pytest cases):

- Under 1250a1e00001, constructed valid historical approved point and pending
  shared links, plus a deliberately invalid cross-video association.
- Upgrade refused the invalid synthetic link with its event ID. The synthetic
  invalid event was explicitly deleted in the disposable test database only;
  upgrade then succeeded without rewriting the remaining links.
- Reviewed and pending historical links retained original IDs, timestamps and
  NULL historical snapshots; legacy linked location/interval edits were
  refused and legacy shared-event review still succeeded.

These are software-engineering results, not empirical validation of spatial
context or behavioural research labels.
