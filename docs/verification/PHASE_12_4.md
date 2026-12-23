# Phase 12.4 verification — Multi-subject Events

## Baseline and acceptance

User-reported Windows Phase 12.3: 23 focused, 75 combined and 3165 full tests
passed (no skips). Alembic head 1220a1e00001 and check clean. Git clean at
5ed6368. The Windows native diagnostic 0x8001010d appeared in the prior run;
its cause has not been resolved by this annotation change.

## Local engineering verification

Linux, Python 3.12, real PostgreSQL, PyTorch CPU, offscreen Qt, local YOLO
checkpoint and sample image. Fresh schema upgrade, clean downgrade to 1220
and re-upgrade completed. Alembic check reported "No new upgrade operations
detected" before and after the regression run.

| Suite | Result |
| --- | --- |
| New multi-subject tests | 61 passed, 1 warning (2.95 s) |
| Annotation/ethogram/subject/database regression | 208 passed, 1 warning (3.55 s) |
| Full suite | 3225 passed, 1 skipped, 1 warning (125.39 s) |

The single skip is the opt-in trusted OSNet pretrained checkpoint test
(`UBAAS_OSNET_WEIGHTS` and `UBAAS_OSNET_WEIGHTS_SHA256` not configured locally).
YOLO opt-in tests ran. The warning is an upstream anyio pytest-plugin
deprecation, unrelated to membership. Windows target: 3226 collected,
3226 passed if the existing real-checkpoint tests are enabled and pass.
Windows Phase 12.4 acceptance is pending.

Extra isolated PostgreSQL smoke checks (not counted as pytest cases):

- A pre-migration approved ordinary annotation and its scalar Subject, timing,
  notes and unknown legacy ethogram definition survived the new migration.
- With a committed three-member event, two concurrent row-level deletions of
  different links yielded one successful commit and one integrity rejection;
  the surviving event retained two participants.
- Populated downgrade refusal is also explicitly covered by the focused suite.

The dedicated integration tests cover canonical membership, scope and active
subjects, one row versus many links, temporal coexistence, rollback on failure,
review and query compatibility, database cardinality and foreign keys, deletion
and archive behaviour, group-aware timeline queries and committed round trips.

These are software-engineering results, not empirical research validation.
