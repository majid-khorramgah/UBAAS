# Phase 9.8 verification — PostgreSQL local continuity review persistence

Researcher confirmed Phase 9.7 on Windows: 51 focused, 102 related and
1753 full-suite tests passed. Phase 9.8 uses the exact 9.5 full source archive
plus the delivered 9.6 Part 1, 9.6 Part 2 and 9.7 archives.

## Observed local verification

Linux Python 3.12, PyTorch 2.16.0+cpu, torchvision 0.29.2+cpu,
PostgreSQL in an isolated disposable database, with the actual local YOLO
checkpoint and sample enabled:

| Suite | Observed result |
| --- | --- |
| Dedicated persistence | 43 passed in 4.69 seconds |
| Persistence + Review + Candidates + Candidate Batch | 145 passed in 4.06 seconds |
| Full project | 1795 passed, 1 skipped in 34.35 seconds |
| Alembic check | No new upgrade operations detected |

One unrelated AnyIO pytest deprecation warning in each run. The optional
pretrained OSNet test was skipped locally; with the user-confirmed prior
Windows test configuration the expected full result is 1796 passed. No
hardware/GPU, real researcher-labelled pedestrian dataset or Windows
verification of this new milestone has been performed here.

## Migration

- Disposable database: upgrade through prior head 77c0a1e00001, upgrade to
  98c0a1e00001, Alembic check clean, downgrade to 77c0a1e00001 and re-upgrade.
- A separate disposable database contained a synthetic pre-existing project
  and video before the migration. Their identifiers and stored attributes
  were preserved on upgrade, downgrade and re-upgrade; the three review
  tables were verified present/absent as expected.
- No live user database was altered. Downgrade deletes new review records.

## Coverage

43 new PostgreSQL tests cover schema/constraints, equivalence to the
9.6 generator on stored tracking results, exact frame slice/source
validation, idempotency, distinct policy/slice, empty and truncated batches,
budgets, persisted status/history after new service construction,
review revision/decision rejection, concurrent duplicate creation and
competing/stale writes, rollback after a simulated post-insert failure,
candidate fingerprint tamper detection, invalid persisted audit sequence,
transition constraint checks, preservation of core Track and raw tracking
observation records, and cascade cleanup with source project deletion.

The audit is application-append-only, not tamper-evident against arbitrary
privileged SQL modification. No appearance embeddings, actual person
identity assignments, GUI, credentials or research footage are distributed.
