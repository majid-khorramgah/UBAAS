
## Phase 18.2 — Subject and Track Panels
Added database-scoped dockable subject and track tables, local filtering, sorting, single-row confirmed CRUD and assignment via existing revision-aware services. Explicit project/video IDs are independent of local preview. First 1000 rows per table; no pagination UI, batch edits, topology tools or overlay synchronization yet. Database operations are synchronous. No schema or dependency changes. Controller tests use mocked services; Qt and live PostgreSQL acceptance remain unverified.

Run `python -m scripts.launch_workspace`, choose Tracking, enter existing project and video IDs and load. Verify sorting/filtering and edits on a disposable research project. Assignment requires reviewer pseudonym, reason and confirmation. Archived records remain visible. Local video is not automatically associated with database scope.
