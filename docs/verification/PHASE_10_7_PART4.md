# Phase 10.7 Part 4 verification

Baseline: researcher-confirmed 2665 passing tests and zero skips in 10.7 Part 3.
Database revision 1072a1e00001.

Local environment: Linux, Python 3.12.16, isolated real PostgreSQL, local genuine
YOLO weights available. Researcher's trusted OSNet source weights not available
locally.

- Dedicated lifecycle/topology tests: 17 passed (2.32 seconds).
- Upgrade through predecessor 1072a1e00001, then head 1073a1e00001: successful.
- Empty compensation journal downgrade/re-upgrade: successful.
- Populated lifecycle journal downgrade rejection: successful.
- The legacy unreferenced deletion compatibility test now uses a genuinely
  legacy repository-generated Track, because TrackService-created Tracks now
  have lifecycle history. A new test confirms the reviewed Track cannot be
  physically deleted.
- Tests exercise lifecycle stack and redo invalidation, creation/interval evidence
  guards, revision gaps, repeated split/merge compensation, stable source/output
  identities, original event mappings, changed/deleted evidence, wrong direction,
  stale/missing tokens, explicit approval, concurrent requests, and rollback
  after a forced journal flush failure.

## Windows reproduction

Back up any important PostgreSQL database before applying the migration. Extract
the phase patch into the existing accepted Part 3 tree.

```powershell
python -m alembic current
python -m alembic upgrade head
python -m alembic check
python -m pytest tests/test_track_lifecycle_topology_revision.py -q
python -m pytest tests/test_track_lifecycle_topology_revision.py tests/test_track_assignment_revision_service.py tests/test_track_state_revision_service.py tests/test_revision_service.py tests/test_research_track_states.py tests/test_manual_bounding_box.py tests/test_track_split_merge.py tests/test_track_subject_assignment.py tests/test_research_track_lifecycle.py -q
python -m pytest tests/ -q -rs
```

With the same eight genuine checkpoint cases enabled as in the researcher's last
run, expected collection is 2682. This is a target, not a result measured on
Windows. No external research validity claim is made by software tests.

- Local full regression: 2681 passed, 1 pre-existing optional trusted OSNet checkpoint skip, zero failures (62.46 s). Dedicated suite: 17 passed. Empty downgrade/re-upgrade, populated downgrade guard and Alembic metadata check passed. Expected Windows collection with all previously enabled checkpoints: 2682.
