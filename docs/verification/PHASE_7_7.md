# Phase 7.7 verification

Date: 2026-12-21.

## Baseline

User Windows run: 1072 passed in 44.56 s (57 dedicated lifecycle tests).
Source archive: UBAAS_Current.zip. Only project source and the supplied
YOLO integration sample/model were used for this review. Local settings
and research media are not included in the update archive.

## Review environment

- Python: 3.12.16
- PostgreSQL: pgserver-managed disposable UTF-8 test database
- SQLAlchemy: 2.1.10
- alembic: 1.20.1
- psycopg: 3.3.10
- pytest: 9.2.0
- torch: 2.6.0+cpu
- torchvision: 0.21.0+cpu
- ultralytics: 8.4.251
- lap: 0.5.14
- opencv-python: 4.14.0.94
- PySide6: 6.12.1
- numpy: 2.3.5
- pgserver: 0.1.4

## Acceptance

- 75 new integration tests collected as part of the full suite.
- Full regression: **1147 passed, 1 warning in 29.48 s**.
- Real checkpoint opt-in enabled with the supplied YOLO11n and bus.jpg.
- Actual ByteTrack and BoT-SORT (fixed-camera and GMC) replay tests passed.
- Alembic upgrade from 30b6c3d00101 to 77c0a1e00001,
  downgrade on the disposable database, and re-upgrade succeeded.
- A pre-existing DetectionRecord sentinel survived that migration cycle.
- Alembic check: No new upgrade operations detected.
- PostgreSQL FK, evidence, session, state, rollback, concurrent-writer,
  and source cascade tests passed.
- One warning: installed anyio pytest plugin PytestRemovedIn10Warning,
  unrelated to the project code.
- Existing README preserved byte for byte as a prefix.

Scientific tracking accuracy, production-scale database throughput,
user-Windows migration/acceptance and approved research identity
assignment remain unverified at this milestone.
