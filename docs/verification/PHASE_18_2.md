
## Phase 18.2 — Subject and Track Panels
Added database-scoped dockable subject and track tables, local filtering, sorting, single-row confirmed CRUD and assignment via existing revision-aware services. Explicit project/video IDs are independent of local preview. First 1000 rows per table; no pagination UI, batch edits, topology tools or overlay synchronization yet. Database operations are synchronous. No schema or dependency changes. Controller tests use mocked services; Qt and live PostgreSQL acceptance remain unverified.

Executed: `python -m pytest tests/test_gui_subject_track_controller.py tests/test_gui_video_session.py tests/test_gui_design_system.py -q -W error::FutureWarning` — 36 passed in 0.56s (11 new). Python compilation passed. Native Qt and live database not tested.
