# Phase 12.4 — Multi-subject Events

## Research intent

An observable interaction is one event, with one category, interval, confidence,
definition snapshot, review status and set of distinct pseudonymous research
Subjects. For example, an observer records S001, S004 and S009 conversing from
12 to 22 seconds. The recording is one event with three participant links,
not three independent observations. Individual WALK, PHONE, or other concurrent
events can be recorded for any participant without changing shared membership.
Repeated interactions receive distinct event IDs. No automatic subject identity
assignment, behavioural inference or exclusivity enforcement is introduced.

## Domain and service API

```python
from src.annotation import BehaviourEventDraft, MultiSubjectEventDraft
from src.database.connection import SessionLocal
from src.services import MultiSubjectEventService

# IDs must be existing active research Subjects in the selected project.
# These numbers are illustrative database identifiers.
with SessionLocal() as session, session.begin():
    service = MultiSubjectEventService(session)
    event = BehaviourEventDraft.interval(
        project_id=1, video_id=7, behaviour_category_id=12,
        start_time=12.0, end_time=22.0,
        notes="Researcher observed a conversation",
    )
    result = service.submit(MultiSubjectEventDraft(event, (1, 4, 9)))
    # result.event_id is the one shared ID; result.participant_ids == (1, 4, 9)
    # result.event.status is pending.
    reread = service.get(1, 7, result.event_id)
    subject_timeline = service.list_for_subject(1, 7, 4)
    video_timeline = service.list_for_video(1, 7)
```

Instantaneous events use `BehaviourEventDraft.instantaneous(...)` as before.
Membership accepts a tuple/list, canonicalized to increasing ID order, with at
least two distinct positive integer IDs. It is not a ranking and has no implicit
primary participant. The snapshot is immutable and detached; the API does not
commit. The savepoint ensures event creation and link insertion succeed or fail
together. The enclosing transaction must commit to persist the result.
New links are validated against active project Subjects under ordered row locks.
Video, category, segment, timings, confidence and definition snapshot use the
existing validated annotation submission path.

Read methods are scoped by project/video; lists include full membership for each
event and exclude ordinary annotations. The legacy event repository's
`get_by_subject` returns both ordinary and shared events once per subject;
`get_by_video` and `get_by_status` continue returning one event row each.
For per-subject counts a shared event may appear in several subjects' results;
for event totals count distinct event IDs (do not sum participant counts).

## Schema and integrity

Migration `1240a1e00001` follows `1220a1e00001`.

- `behavioural_events.is_multi_subject`: non-null boolean, default false.
  Existing single-subject and unattributed events remain unchanged.
- `event_subjects(event_id, subject_id, project_id)`: composite primary key
  (event_id, subject_id), subject lookup index, composite foreign keys to both
  event and subject ensure project agreement.
- A shared event cannot have scalar subject_id or track_id.
- Deferred PostgreSQL constraint triggers require two or more links for shared
  events, and zero links for ordinary events, at transaction completion.
  Parent-row writes serialize membership mutation, including concurrent direct
  row-level SQL mutations. Normal callers keep these constraints deferred.
- Deletion of an event cascades to its membership; a linked subject cannot be
  physically erased independently. Subject archiving retains links and prevents
  new use through the service. Deleting the parent project/video follows its
  existing cascade policy. Downgrade refuses to erase populated group history.

The existing researcher review operation is still applicable to the one event.
Approved/rejected status applies to all participants. A legacy repository update
cannot change the shared event's time, category, confidence, segment or scalar
identity; notes and validation status remain available. Membership editing and
audited annotation revisions will be handled in later stages. Existing hard
event deletion behaviour is not replaced here.

## Explicit boundaries

Participants are researcher-selected **Subject IDs**, not raw tracker IDs.
The group event has video and optional segment scope, but no per-participant
Track ID, roles, or automatic verification of each person's visibility or
presence in the chosen video. Subject membership is not proof of co-presence;
the researcher must confirm observable evidence. No permanent identity
association, Re-ID approval, or track relinking occurs. The model intentionally
supports all ethogram categories; Phase 12.5 defines distinct SOCIAL and GROUP
operational definitions. No category-based overlap limits are applied in 12.4.
An approved event satisfies only the approval gate, not dataset-quality checks.
UI binding, participant correction history, and group-aware training/export
remain future stages.

## Installation and verification

```powershell
python -m alembic current
python -m alembic upgrade head
python -m alembic check
python -m pytest tests/test_multi_subject_events.py tests/test_multi_subject_event_service.py -q
python -m pytest tests/ -q -rs
```

No new Python dependency. Use the existing unified requirements.txt.


## Phase 12.5 extension

When a category's operational profile is activated, shared submission now
requires a matching immutable observation/evidence record. GROUP needs positive
duration; SOCIAL may be instantaneous or durational. The event snapshot retains
the evidence and the existing shared-event member linkage remains independent.
Unprofiled historical events retain their original semantics. See
[SOCIAL_GROUP_OPERATIONAL_DEFINITIONS.md](SOCIAL_GROUP_OPERATIONAL_DEFINITIONS.md).


## Phase 12.6 extension

A shared event has at most one segment association. The scoped association
service supports pending reassignment without altering participants, operational
evidence or timestamps; query by segment returns full membership.
See [Segment association](SEGMENT_ASSOCIATION.md).

### Phase 12.7 group-aware corrections

The managed revision service atomically corrects complete membership and
operational evidence; edits return the event to pending, retain its ID and
append an audit record. Earlier membership and evidence remain in its journal.
See [Validation and revisions](BEHAVIOUR_VALIDATION_REVISIONS.md).
