# Phase 12.6 — Segment Association

## Purpose and timing rules

Spatial segments are logical location/time windows on an existing source video.
They do not cut, modify or duplicate video files. All annotation and segment
times remain absolute **seconds from the beginning of that source video**.
Location labels are supplied by the researcher; this is temporal association,
not automatic GPS, scene recognition or physical location identification.

An ordinary or shared behavioural event may have zero or one segment association.
The association applies to the whole event and does not change participants,
tracks, operational evidence, review status, confidence or timestamps.

| Resolution | Meaning | Automatic result |
| --- | --- | --- |
| unique | Exactly one segment fully contains the event | Associate that segment |
| ambiguous | More than one segment fully contains the event | Leave unassigned |
| crosses_boundary | Some segments overlap the event, but none contains it completely | Leave unassigned |
| no_match | No segment overlaps the event | Leave unassigned |

Durational events can end exactly at their segment's end. For automatic
instantaneous association, segment windows are half-open [start, end).
Thus a point at an adjacent boundary selects the following segment, and a point
at the end of the last segment has no automatic match. Manual association retains
the original inclusive endpoint behaviour of the legacy annotation API:
a point exactly at a segment's end may be explicitly assigned to that segment.
This preserves historical observations and requires a deliberate researcher choice.

If a uniquely containing window overlaps other windows that only partially
cover the event, the uniquely containing window is selected. Overlap between
catalogue segments is intentionally allowed. A resolution is based on the
catalogue as observed by the read; it is not a permanent non-overlap constraint.
The database revalidates the final chosen link at write time. No automatic
clipping, splitting, merging, duplicate event creation, or deletion of original
timestamps is performed.

### Example

| Segment | Location | Interval |
| --- | --- | --- |
| 101 | Market street | 0–60 s |
| 102 | Public square | 60–120 s |

A WALK at 10–20 s belongs to 101; a SOCIAL at 75–85 s belongs to 102;
a GROUP at 55–65 s crosses the boundary and remains unassigned. A researcher
may create separate valid observations only if the underlying coding protocol
supports that interpretation. The system never silently splits one event.

## Create and edit catalogue segments

```python
from src.database.connection import SessionLocal
from src.services import SegmentAssociationService

# Illustrative IDs; use an actual project/video with known duration >= 120 s.
with SessionLocal() as session, session.begin():
    service = SegmentAssociationService(session)
    market = service.create_segment(
        project_id=1, video_id=7, location_name="Market street",
        start_time=0, end_time=60, city="Example city", country="Example country",
    )
    square = service.create_segment(1, 7, "Public square", 60, 120)
    resolution = service.resolve(1, 7, 75, 85)
    assert resolution.selected_segment_id == square.segment_id
    assert service.list_segments(1, 7) == (market, square)
```

Catalogue creation requires a known finite video duration, nonempty location name,
positive finite segment duration and interval within the source video. The service
supports changing location fields, start/end, description and notes where safe.
Segments cannot move between videos. Edits cannot exclude linked events.
An existing segment with historical links whose original segment snapshot is
unknown cannot have its location or interval changed; non-identifying
description/notes edits remain available. Deleting any segment with a linked
event is forbidden. Deliberate whole-video/project deletion retains existing
parent cascade behaviour; this does not introduce a new project deletion tool.

## Submit events, use suggestions and override the association

```python
from src.annotation import BehaviourEventDraft, MultiSubjectEventDraft
from src.database.connection import SessionLocal
from src.services import BehaviourDomainService, MultiSubjectEventService, SegmentAssociationService

with SessionLocal() as session, session.begin():
    # project 1, video 7, existing category 12, research subject 4
    draft = BehaviourEventDraft.interval(1, 7, 12, 75, 85, subject_id=4)
    result = BehaviourDomainService(session).submit(draft)
    service = SegmentAssociationService(session)
    saved = service.get_link(1, 7, result.event_id)
    # saved.segment_id identifies the association; saved.recorded_segment
    # captures its original location/interval (None for unassigned/legacy links).
```

Default behaviour in AnnotationService.create_event, BehaviourDomainService.submit,
and MultiSubjectEventService.submit is automatic unique containment when the
draft does not identify a segment. Supply `segment_id` for explicit selection;
the supplied segment must contain the event and belong to the same project/video.
Pass `auto_associate_segment=False` to intentionally retain an unassigned event,
even if a unique segment exists. The low-level repository only validates a
supplied link and does not automatically resolve an omitted ID.

`SegmentAssociationService.associate(project_id, video_id, event_id, segment_id)`
explicitly sets a different link on a pending ordinary or shared event.
Pass None to clear the link. Scope and full containment are validated; no
retiming or participant mutation occurs. A same-link request is idempotent.
Approved/rejected links and associated event timing are protected; their
correction requires the later revision workflow. Pending link changes replace
the current association snapshot; this stage does not introduce audited
undo/redo or association revision history.

`list_event_links(project_id, video_id, segment_id)` returns one association
per event. `BehaviouralEventRepository.get_by_segment` returns the event rows;
`MultiSubjectEventService.list_for_segment` returns complete shared membership
and operational evidence. Passing None selects unassigned events in the scope.
No event row is replicated per participant in a segment event count.

## Persistence and migration

Revision `1260a1e00001` follows `1250a1e00001` and uses the existing
`spatial_segments` catalogue. It adds:

- a video-scoped composite foreign key for the optional event link and an event
  segment lookup index (deferred NO ACTION rather than silent SET NULL);
- a database-captured JSONB segment_snapshot recording segment ID, video ID,
  location name, city/country and interval at new association (or pending
  association/linked-time change);
- event-link, segment catalogue and video-scope triggers. Parent-row writes
  serialize relevant link/bound changes, including at repeatable-read isolation.
  PostgreSQL may abort competing transactions; callers must roll back and retry
  where appropriate. No automatic re-association occurs on catalogue edits.

An existing event's captured location/bounds remain unchanged if a catalogue
entry is safely edited; future links capture the new metadata. Revision history
of notes/description is not part of this snapshot. Pre-migration links retain
their IDs and timestamps; unknown historical snapshots stay NULL (no fabrication).
Before modifying schema, the migration checks historical catalogue bounds and
linked event scope/containment. If invalid data exists it fails with the offending
ID; correct it explicitly after inspecting the original observation. The migration
never silently deletes, detaches or relabels historical records. Downgrade refuses
to discard captured association history.

## Boundaries

Spatial segmentation in this stage is time-and-location metadata, not image-space
geofencing or optical tracking. Group events have one shared segment; no
per-participant location proof is inferred. The application preserves versioned
SOCIAL/GROUP evidence and existing researcher approval. Full annotation review
and revision contracts follow in Phase 12.7. GUI bindings and group-aware
exports/analysis remain later stages.

## Verification

```powershell
python -m alembic current
python -m alembic upgrade head
python -m alembic check
python -m pytest tests/test_segment_association.py tests/test_segment_association_service.py -q
python -m pytest tests/ -q -rs
```

No new Python dependencies.

### Phase 12.7 managed revisions

Managed corrections can change segment links and timing after reopening the
annotation to pending, preserving the previous location snapshot in the journal.
The existing pending-link shortcut remains available for legacy events only;
managed events require an audited correction. See
[Validation and revisions](BEHAVIOUR_VALIDATION_REVISIONS.md).
