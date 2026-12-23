# Phase 13.2 verification — Event creation and editing

Baseline: local Phase 13.1 (3488 passed, one opt-in skip).
Environment: Linux / Python 3.12, disposable PostgreSQL, PySide6 offscreen,
existing YOLO checkpoint and sample.

| Test group | Result |
| --- | --- |
| New manual event tests | 29 collected (15 domain, 9 PostgreSQL, 5 Qt) |
| New tests + Phase 13.1 selection | 64 passed, 1 upstream warning (3.60 s) |
| Related behaviour, assignment and lifecycle suites | 340 passed, 1 upstream warning (8.86 s) |
| Full suite | 3517 passed, 1 skip, 1 upstream warning (96.61 s) |
| Final form-layout domain/Qt recheck | 20 passed, 9 deselected, 1 upstream warning (2.04 s) |

Tests cover scope and versioned request validation, instantaneous/duration
contracts, repeated/concurrent event creation, multi-subject/track conversions,
approval reopening, stale identity/category and revision rejection, failed-edit
atomicity, unassigned segments, and exclusion of unmanaged events. Qt tests
cover explicit selection, write handoff, busy/error state, interval entry,
scope reset, existing-event loading and definition changes. The native widget
layout was inspected offscreen; irrelevant evidence rows were then hidden and
the domain/Qt subset was rerun. No claim of full desktop workflow, long-duration
concurrency stress, live Windows interaction, or scientific validation.

The existing optional trusted pretrained OSNet checkpoint verification skipped
locally because its two environment variables were not provided. All existing
YOLO integration tests ran. One upstream anyio deprecation warning remains.
No dependency or schema changes. Alembic upgrade and both checks clean,
existing head 1270a1e00001. Windows collection target 3518 if the baseline
matches and all previous tests are enabled. Windows acceptance pending.

Next: Phase 13.3 — Timeline Event Operations.
