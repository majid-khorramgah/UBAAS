# Phase 10.7 Part 5 — Unified revision history and integration

## Purpose

`UnifiedRevisionService` gives the research GUI and other clients one read API
and one explicit domain-selected compensation API. It projects the original
database journals rather than copying, rewriting or backfilling history. The
existing transactional services remain the sole mutation path. Raw detector and
tracker observations, Re-ID proposals and behavioural labels are not part of the
revision ledger.

| Domain | Source journal(s) | Mutation token |
| --- | --- | --- |
| box | bounding_box_revisions | Box-local revision |
| state | research_track_states, track_state_revisions | Track revision |
| assignment | track_assignment_decisions, track_assignment_revisions | Track revision |
| lifecycle | track_lifecycle_revisions | Track revision |
| topology | track_edit_operations, track_topology_revisions | All participant Track revisions |

No schema or dependency changes: head remains 1073a1e00001.

## Reading history

```python
from src.database.connection import SessionLocal
from src.services import UnifiedRevisionService

service = UnifiedRevisionService(SessionLocal)
page = service.history(project_id, video_id, track_id=track_id, limit=100)
for entry in page.entries:
    record = entry.to_dict()  # detached JSON-serializable representation
    print(entry.domain, entry.operation, entry.track_ids, entry.created_at)

if page.next_cursor is not None:
    next_page = service.history(project_id, video_id, track_id=track_id,
                                after=page.next_cursor, limit=100)
```

Omit track_id for all Tracks in a video. Domain is optional and accepts one of
box, state, assignment, lifecycle or topology. Every read validates project/video
scope and optional Track membership. A split/merge operation is returned once per
history result, even if it concerns several Tracks; its participant IDs and
original move count remain visible. Exact event move records remain available
through TrackEditService.list_event_moves. Historical records for archived Tracks
are readable. No fabricated history for legacy records.

The result includes domain, source journal and row ID (the journal/ID pair is
unique), operation, participant IDs, review pseudonym/reason, recorded timestamp,
revision tokens when known, target ID when present and domain-specific details.
Box history has its local revision, not a fictional historical Track revision.
Topology operations include recorded source archived revisions and, for
compensations, actual before/after participant revision mappings. There is no
single Track revision for a multi-Track topology operation. Original lifecycle
rows may have no reviewer ID, as their prior API did not require one.

Records are immutable dataclasses containing recursively frozen detail mappings;
to_dict() makes an independent JSON-compatible copy. Page size is 1–1000. The SQL
UNION ALL query is scoped and filtered before bounded keyset pagination. The
ordering is ascending (recorded timestamp, journal name, journal row ID),
deterministic for equal timestamps. Cursor reuse is for the same project/video/
Track/domain filter. Each page is one SQL statement; separate pages are not a
long-lived snapshot. A concurrent commit with an earlier recorded timestamp may
require refreshing from the start. The order is not commit order or a causal
global Undo order.

## Explicit researcher-approved Undo/Redo

Select a domain and the relevant object; read the current token(s) before
confirmation. The service validates argument shape and delegates to the existing
atomic domain service. No global last-action undo, automatic cross-domain
rollback, silent retry, or rebase is performed.

```python
from src.services import TrackService
tracks = TrackService(SessionLocal)
track = tracks.get(project_id, video_id, track_id)
service.apply(project_id, video_id, domain="assignment", operation="undo",
              track_id=track_id, expected_revision=track.revision,
              confirmed=True, reviewer_id="R-01", reason="Reviewed assignment")
```

For box supply track_id, box_id and the **box-local** expected_revision.
For topology supply topology_operation_id and expected_revisions (mapping all
participant Track IDs to current revision integers), not a single Track ID.
For state, assignment and lifecycle supply track_id and the current Track
revision. Each call returns the original domain-specific result snapshot.
Redo requires another explicit confirmation and fresh tokens.

Existing protections are preserved: rejected approvals/stale revisions,
out-of-scope targets, incompatible linked annotations, archived or suspended
Tracks, revision gaps, redo invalidation and topology restrictions. A history row
is evidence of a past operation, not a guarantee of current reversibility.
Topology with later participant changes or research geometry/state still blocks
compensation. Lifecycle replay remains bounded by consecutive revision segments.
No arbitrary standalone event reassignment undo or global chronological
cross-domain stack is introduced.

## Acceptance

The integration suite records and compensates all five domains, verifies their
original journals and unified projection, checks paging/filter/scope and JSON
serialization, validates dispatch arguments and verifies that cross-domain
conflicts do not bypass protections. Existing domain tests and full regression
remain the regression oracle. See verification/PHASE_10_7_PART5.md.
