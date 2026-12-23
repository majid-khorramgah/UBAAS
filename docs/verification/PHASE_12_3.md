# Phase 12.3 verification

Baseline Windows phase 12.2: 3142 passed, migration 1220a1e00001, Alembic check clean. Native Qt diagnostic 0x8001010d remains unresolved.

Local: 56 passed across temporal, domain and ethogram unit suites (22 new temporal cases). One new PostgreSQL integration test could not collect because DATABASE_URL is not configured. Full regression pending; expected 3165 tests if all pass.

Run `python -m pytest tests/test_behaviour_temporal.py tests/test_behaviour_temporal_integration.py -q` and `python -m pytest tests/ -q -rs` on configured Windows environment. Engineering tests do not establish scientific validity.
