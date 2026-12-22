# Research Track Management Integrity — Phase 10.8

## Purpose

Validate the persisted research Track management workflow before trajectory development. The audit is a diagnostic complement to the transactional domain services and PostgreSQL constraints, not a repair mechanism, scientific validation protocol, or replacement for researcher approval.

## API

```python
from src.database.connection import SessionLocal
from src.services import TrackIntegrityService

report = TrackIntegrityService(SessionLocal).inspect(project_id=1, video_id=1)
print(report.passed)
print(report.to_dict())
```

Supply real project/video IDs. Each invocation opens a fresh PostgreSQL transaction at REPEATABLE READ with READ ONLY enabled. It reads a consistent snapshot without row locks or writes. The report contains scope, record counts, immutable findings (code, domain, entity_id, message, severity) and `passed`, which is false if any error is found. Unknown video duration is a warning when there are Tracks; dependent geometry/state validation can independently report errors. Invalid or nonexistent scope is rejected. Findings are sorted by domain, entity ID and code for stable presentation. No foreign-video event contents are included in foreign-link diagnostics.

## Checks

- Track interval, duration and Subject project scope; linked event scope, interval and Subject consistency, including incoming links from a foreign video.
- Current and historical manual box coordinates and nominal frame timestamp; persisted box state, local revision number and journal replay.
- Research state interval/value validation and compensation replay (visibility, continuity and identity); Track/Subject decisions and compensation replay against the live link and historical Subject scope.
- Lifecycle journal replay and snapshot structure; compare the latest lifecycle snapshot to the live Track when its revision is still current.
- Split/merge participants, compensation history, suspended participant state, event move counts and source/result provenance.
- Duplicate or future Track revision tokens across the journal domains that persist shared Track revisions. Geometry uses local box revisions and is not assigned fabricated Track tokens.

Archived Tracks, detached Subjects with retained historical event labels, missing shared revision numbers, and later legitimate edits that prevent undo are not automatically treated as corruption. Original split/merge provenance is retained after a legitimately deleted or subsequently moved event.

## Command-line audit

```powershell
python -m scripts.audit_research_tracks --project-id 1 --video-id 1
```

Exit code 0 = no errors (warnings may exist), 1 = integrity findings with errors, 2 = invalid scope or argument. Unexpected database/infrastructure errors propagate rather than being reported as a successful inspection. Report output is JSON on a completed inspection; scope errors are reported to stderr. Do not use the example IDs without checking the database. Review findings through existing researcher-approved services; do not directly update historical journals to silence an error.

## Acceptance coverage

The new pytest suite uses the real PostgreSQL schema and existing service fixtures to exercise lifecycle, assignment, box and state compensation, topology, unified history, and annotation consistency in a mixed workflow. Deliberate direct SQL corruption is detected without modification; tests also verify foreign scope isolation, read-only snapshot behavior, CLI status codes, concurrent assignment versus annotation serialization, and unchanged original detection/tracking/Re-ID rows during research edits. All such corruption is confined to isolated test fixtures, not a research database.

## Limits

The audit loads the selected video's related research records into memory; a large-video streaming audit and benchmarking are not included. It is not a tamper-proof ledger, does not detect every possible administrative SQL inconsistency or authenticate a reviewer, and a passing snapshot does not authorize a future edit. It does not reconstruct missing history or provide global undo/rebase, assess tracking/Re-ID accuracy or scientific validity, or implement trajectory editing. Existing guards (including explicit approval and preservation of original inference records) remain authoritative. No new migration, dependency or model weight is required. PostgreSQL head remains `1073a1e00001`.
