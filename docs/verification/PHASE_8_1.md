# Phase 8.1 — verification record

Date: 2026-12-21.

## Baseline

Phase 7.7 user Windows acceptance: 75 dedicated tests passed in 48.91 s,
1147 total passed in 89.19 s after applying Alembic revision 77c0a1e00001.

## Review environment

- Python 3.12.16
- PostgreSQL 16.2 (disposable UTF-8 pgserver database)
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

- 118 new tests collected within full regression.
- Full regression: **1265 passed, 1 warning in 132.11 s**.
- Genuine YOLO integration opt-in using the supplied checkpoint and bus.jpg.
- New native reference, curated MOT parsing, split overlap, CLI and
  PostgreSQL real ByteTrack alignment tests passed.
- Synthetic example CLI correctly reports 3 frames, 1 empty frame,
  2 reference IDs and 3 boxes, without claiming scientific performance.
- Alembic check: No new upgrade operations detected.
- No new dependencies, model assets, schema or migrations.
- Existing README, CHANGELOG and edited documentation preserved byte
  for byte as prefixes; unrelated existing source files unchanged.
- Single warning: installed anyio pytest plugin PytestRemovedIn10Warning.

Limitations: no external benchmark download, official ignore/distractor
preprocessing, full leakage verification, expert annotation quality
verification, metrics, or production-scale performance claims. The
synthetic example is not research ground truth. Pending user-Windows
acceptance, Phase 8.2 implements metric evaluation.
