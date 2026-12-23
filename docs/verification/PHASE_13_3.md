# Phase 13.3 verification — Timeline event operations

Baseline: local Phase 13.2, 3517 passed + one opt-in checkpoint skip.
Environment: Linux / Python 3.12, disposable PostgreSQL, PySide6 offscreen,
existing real YOLO checkpoint and sample.

| Group | Result |
| --- | --- |
| New timeline tests | 39 collected (25 domain, 9 PostgreSQL, 5 Qt) |
| Timeline + event editor + selection suites | 103 passed, 1 upstream warning (4.34 s) |
| Related behaviour, assignment and lifecycle suites | 379 passed, 1 upstream warning (14.41 s) |
| Full suite | 3556 passed, 1 skipped, 1 upstream warning (98.58 s) |
| Final picker/seek/layout and domain subset recheck | 30 passed, 9 deselected, 1 upstream warning (2.06 s) |

Domain tests exercise move/resize, boundaries, no-op, point events, scope and
uniqueness, overlap, shared projections and filters. Real PostgreSQL verifies
pending reopening of approval, unchanged fields and recorded correction,
revision conflicts, segment keep/automatic/unassigned, operational attestation,
definition changes, track interval, scope and unmanaged exclusion. Offscreen
Qt tests selection/seek, save handoff and busy/error state, shared filter,
picker, attestation, drag and resize, zoom and reset. The visual preview was
inspected offscreen; picker/text feedback and inbound playhead separation
were refined, and the domain/Qt subset was rerun on the final code. Full-suite
regression ran before these last small UI/no-op refinements; no Windows
desktop integration or large-scale stress benchmark is claimed.

One existing trusted pretrained OSNet checkpoint test skipped because its
weight and SHA-256 variables were not provided locally. YOLO integrations ran.
One upstream anyio deprecation warning remains. Alembic upgrade and both checks
clean at the existing head 1270a1e00001. No new dependencies/migrations.
Expected Windows collection 3557 (with the OSNet opt-in configured).
Research validation and Windows acceptance pending.

Next: Phase 13.4 — Batch Annotation and Keyboard Shortcuts.
