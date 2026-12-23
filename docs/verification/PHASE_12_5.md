# Phase 12.5 verification — Distinct SOCIAL/GROUP Operational Definitions

## Baseline

User-reported Windows Phase 12.4: 61 focused, 208 combined, 3226 full tests
passed, no skips. Migration 1240a1e00001 and Alembic check clean. Git clean at
3121f49. The native Windows diagnostic 0x8001010d still appeared during the
previous regression; this phase does not address the separate native Qt issue.

## Local engineering verification

Linux, Python 3.12, real PostgreSQL, PyTorch CPU, offscreen Qt, local YOLO
checkpoint and sample image. Fresh schema upgraded to 1250a1e00001, empty
downgrade to 1240a1e00001 and re-upgrade succeeded. Both pre- and post-regression
Alembic checks reported "No new upgrade operations detected".

| Suite | Result |
| --- | --- |
| Operational profiles and event integration | 87 passed, 1 warning (2.64 s) |
| Behaviour, shared events, ethogram, subject, database regression | 295 passed, 1 warning (4.98 s) |
| Full suite | 3312 passed, 1 skipped, 1 warning (80.99 s) |

The single skip is the opt-in trusted OSNet pretrained checkpoint
(`UBAAS_OSNET_WEIGHTS` and `UBAAS_OSNET_WEIGHTS_SHA256` not configured locally).
Real YOLO opt-in tests ran. The warning originates in the upstream anyio pytest
plugin (CallSpec2 deprecation). Windows Phase 12.5 acceptance is pending;
expected collection is 3313 tests, all expected to pass if existing genuine
checkpoint tests are enabled and pass.

The new tests include independent operational definitions, evidence vocabulary,
canonicalization, cue incompatibility, timing, multi-subject scope, concurrent
behaviours, explicit profile activation and adoption, rollback, persistence,
historical snapshot retention, review, direct database shape constraints, binding
trigger, group interval requirement, downgrade refusal and CLI preview/apply.

Extra isolated PostgreSQL smoke check (not counted as pytest cases):
a scalar approved SOCIAL annotation and a two-participant shared historical
SOCIAL annotation were inserted under migration 1240a1e00001; upgrade to
1250a1e00001 preserved category definition, scalar identity, shared membership
and historical snapshot. Explicit subsequent profile adoption did not prevent
review of the legacy shared annotation or rewrite its evidence.

The proposed codebook and software validation do not establish inter-rater
agreement, empirical activity recognition accuracy, or scientific validity.
