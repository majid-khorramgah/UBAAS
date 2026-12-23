# Phase 13.4 verification — Batch annotation and keyboard shortcuts

Baseline: local Phase 13.3 (3556 passed + one trusted OSNet opt-in skip).
Environment: Linux / Python 3.12, disposable PostgreSQL, PySide6 offscreen,
existing real YOLO checkpoint and sample.

| Group | Result |
| --- | --- |
| New batch/shortcut/ethogram tests | 31 collected (16 domain, 8 PostgreSQL, 7 Qt) |
| New + timeline + event editor + selection suites | 134 passed, 1 upstream warning (4.17 s) |
| Related behaviour, assignment and lifecycle suites | 410 passed, 1 upstream warning (11.67 s) |
| Full suite | 3587 passed, 1 skipped, 1 upstream warning (89.31 s) |
| Final batch + ethogram suites recheck | 44 passed, 1 upstream warning (2.09 s) |

Domain tests cover immutable editable drafts, duplicate/scope/size guards,
existing-revision exclusion and normalized unique shortcuts. PostgreSQL tests
cover atomic rollback including a successful first row, failed row reporting,
pending events/shared membership, stale category/track, empty batch,
ethogram create/edit/archival/reactivation with shortcut conflict and scope
checks, and historical event preservation. Qt tests include explicit focused
shortcut activation, no shortcut capture in text fields, queue/edit/remove,
save/error retention, scope switching and ethogram create/edit/archive handoff.

Batch and ethogram widgets visually inspected offscreen. The full regression
preceded final small refinements (clear per-observation fields after queueing,
refresh ethogram ORM rows before checks, disable conflicting legacy shortcuts
without blocking the demo ethogram editor). Final targeted recheck included
the new batch suite and both existing ethogram suites. This is not a
concurrency stress benchmark, complete cross-platform desktop or scientific
validation. Batch IDs/session recovery, full category revision audit, global
keyboard bindings, full GUI/workspace editability and persisted event
review/recovery remain planned work.

No new dependencies/migrations; Alembic upgrade and checks clean at existing
head 1270a1e00001. Only trusted-pretrained-OSNet checkpoint skip (weight and
SHA-256 not configured locally); all YOLO integrations ran. One upstream
anyio deprecation warning remains. Expected Windows collection 3588, not
yet verified.

Next: Phase 13.5 — Notes and Confidence Fields.
