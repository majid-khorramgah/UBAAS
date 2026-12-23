# Phase 13.5 — Notes and Confidence Fields

## Purpose

Record researcher observations and uncertainty on managed behavioural events,
independently of their time, participants and behaviour classification.
The same individual can have several overlapping events, each with its own
note, confidence and revision history. A shared multi-subject event has one
metadata record, not one copy per participant.

## Metadata contract

| Field | Keep | Set | Clear |
| --- | --- | --- | --- |
| Notes | Preserve existing text exactly | Nonblank Unicode plain text, up to 10,000 characters; multiline supported | Store NULL |
| Confidence | Preserve current value | Finite numeric value from 0 to 1 inclusive | Store NULL (unrated) |

Notes are optional; leading/trailing whitespace and line breaks in valid
nonblank notes are preserved. NUL and surrogate code points are rejected.
Existing longer or blank legacy notes can be retained or explicitly cleared,
not silently truncated. Newly created and changed notes use the new limit.
Confidence 0.0 is a valid explicit low value, not missing data. Boolean,
NaN, infinity and out-of-range values are invalid. No score is supplied
automatically when it is absent. Confidence is a stored observation metadata
field, not an automatically calibrated probability, proof of correct
behaviour or separate manual/AI provenance field.

## Workflow

1. Choose an active project/video and a managed event.
2. Select Keep, Set or Clear independently for each field.
3. Enter the researcher identifier and reason for the edit.
4. Save explicitly. A correction creates a pending revision; even previously
   approved or rejected events return to pending and require independent review.
5. The existing journal retains before/after state, actor, reason and revision.

No-op edits are rejected. A stale revision must be refreshed and the change
reconsidered; it is not overwritten. Current event snapshots are detached.
Scope, revision and managed authorization checks are performed by the existing
managed writer within a savepoint. A metadata-only correction changes only
notes, confidence and validation status; the behaviour/category and historical
definition snapshot, interval, track, participants, segment and operational
evidence remain unchanged. An archived ethogram definition is retained in
historical metadata; ordinary approval/link validation still applies later.
No automatic legacy adoption, classification, identity update, physical deletion,
or automatic approval occurs.

The service relies on the existing managed journal and transaction ownership:
the caller commits or rolls back. Legacy unmanaged events remain outside this
editor until deliberately adopted through the existing managed workflow.
Direct legacy/database writes are not endorsed by this API; invalid stored
confidence must be resolved rather than silently coerced.

## Confidence filter

The catalogue can show all events, unrated events, rated events below a selected
threshold or rated events at/above it. The threshold is inclusive only in the
at/above mode. Filtering does not revise or approve an event.

## Standalone PySide6 preview

From the repository root:

```powershell
python -m scripts.demo_event_metadata
```

Four synthetic events demonstrate approved, pending and rejected status,
multiline-capable notes, zero and unrated confidence. The preview validates
drafts but never persists changes.

For an existing, intentionally selected project and video:

```powershell
python -m scripts.demo_event_metadata --project 1 --video 1
```

Replace 1 with the actual IDs. Live mode loads the managed catalogue and
commits only an explicit successful save. Selecting a different event,
changing the filter or reloading resets the draft; failed saves retain it.
The panel is reusable but not yet part of the final integrated desktop.

## Integration

- `src/annotation/event_metadata.py`: immutable metadata contracts and filtering.
- `src/services/event_metadata_service.py`: scoped list/current/history/save.
- `src/services/behaviour_revision_service.py`: managed metadata-only writer.
- `src/gui/event_metadata_editor.py`: embeddable editor.
- `scripts/demo_event_metadata.py`: synthetic/live preview.
- `tests/test_event_metadata.py`: pure, PostgreSQL and Qt cases.

The existing database notes/confidence fields and revision journal are reused.
No additional migration or requirements are necessary. The next step is
Phase 13.6 — Validation and Approval. Full desktop integration and theme
management are planned for Phase 18.
