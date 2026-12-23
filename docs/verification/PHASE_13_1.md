# Phase 13.1 verification — Subject and track selection

Baseline: Phase 12.8 source tree, local 3453 passed and one trusted
pretrained OSNet opt-in skip. Windows Phase 12.8 output not supplied.

Environment: Linux / Python 3.12, disposable PostgreSQL, PySide6 offscreen
Qt; existing local YOLO checkpoint and sample for full regression.

| Test group | Result |
| --- | --- |
| Pure selection model | 18 passed |
| PostgreSQL selection service | 10 passed |
| Qt selection widget | 7 passed |
| All new tests, final layout | 35 passed, 1 upstream warning (1.80 s) |
| Related behaviour, assignment and lifecycle suites | 311 passed, 1 upstream warning (8.86 s) |

The PostgreSQL tests create synthetic scoped catalogues and roll back all writes.
They verify scope, time boundaries, archived records/linked identities,
assigned versus unassigned tracks, stale assignments and revisions,
distinct members and locked handoff to current pending managed ordinary/shared
events. The Qt suite checks real widgets, explicit Apply, clearing, mode
changes and reload invalidation. An offscreen render was visually inspected
after compacting the single-selection combo rows. The synthetic demo is
independent of database or model weights. Live demo database behaviour is
covered at service level; a complete Windows desktop playback session is
not assessed.

No migrations/dependencies added. Selection is separate from identity
assignment, event editing and model inference. A Subject selection does not
assert presence in a frame; Track selection checks its recorded interval only.
No full desktop, authentication or scientific validation is claimed.

## Final full regression

Final layout tested on the complete source: **3488 passed, 1 skipped,
1 warning in 86.95 s**. The optional trusted pretrained OSNet checkpoint
test was skipped because its required model and SHA-256 variables were
not configured. Existing anyio CallSpec2 deprecation warning remains.
Alembic upgrade and both checks reported no new upgrade operations at
1270a1e00001. Expected Windows collection 3489, Windows acceptance pending.

Next: Phase 13.2 — Event Creation and Editing.
