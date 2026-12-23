# Phase 12.7 — Behaviour validation and revision contracts

## Research rules

The unit of annotation remains one observable behavioural event, not one
mutually exclusive label per person. Sequential and repeated events retain
their own IDs; simultaneous WALK and PHONE, and independently evidenced
SOCIAL and GROUP events, are supported.

The overlap validator uses captured ethogram codes and explicitly declared
exclusive groups, not a global label/dimension exclusion. Only different codes
in the same nonempty exclusive group, overlapping in the same project/video,
with a common explicitly identified Subject or the same Track, conflict.
Duration intervals are half-open; instantaneous events are points. Shared
events compare the intersection of full participant membership.

| Finding | Severity / policy |
|---|---|
| Exclusive overlap with approved event | Error; approval blocked |
| Exclusive overlap with pending event | Warning; the first approved event takes precedence |
| Same-code exact duplicate | Warning, not silently deleted |
| Missing target definition snapshot | Error; correct with a valid definition before approval |
| Missing peer definition snapshot | Warning; historical definition is not guessed |
| Unassigned segment or identity | Warning; no automatic inference |
| Rejected peer or independent behaviour | No overlap conflict |

Before approval, the service also checks current video bounds, active
category, subject/track scope and assignment, segment containment, member
scope/activity and captured operational evidence. Rejection does not require
the content to pass those checks. Validation reports are overlap diagnostics,
not an exhaustive semantic or scientific quality score. No confidence threshold
can auto-approve labels.

## Lifecycle

Use `BehaviourRevisionService` for newly managed events. The caller owns
the SQLAlchemy transaction (commit/rollback); each mutation uses a savepoint.
PostgreSQL READ COMMITTED and the default deferred integrity constraints
are required. The revision is an optimistic concurrency token.

| Operation | Result |
|---|---|
| submit | New pending event, revision 1 |
| adopt | Existing legacy event, revision 1, pending; original status/content recorded in before_state |
| review | Pending -> approved or rejected, new revision |
| correct | Full replacement draft, same event ID, new pending revision |
| restore | Content from an earlier recorded revision, same ID, new pending revision |
| history | Ordered immutable journal entries |
| current | Current recorded revision |
| validate | Read-only overlap diagnostics |
| is_training_eligible | Current managed approval gate only |

Every mutating call requires a nonblank actor and reason; the actor is a
caller-provided identifier, not authentication. Correct/restore never transfer
a previous approval. `restore` is forward-only recovery: undo or redo of content
is a new revision selecting the desired earlier entry, rather than rewriting the
journal or moving a mutable history pointer.

Correction supports ordinary/shared conversion, membership, category,
operational evidence, subject/track, timing, confidence, notes and segment.
Project/video and event ID are invariant. All references are revalidated
against the current catalogue. Correct/restore capture the **current** active
ethogram definition, not an outdated definition; historical evidence must
still satisfy that profile. A segment snapshot is recaptured when the logical
link or timing changes, otherwise the existing snapshot remains. An old link
with unknown location history remains unknown if unchanged. Restoration
therefore restores editable content, not a byte-identical historical record
or previous approval. Archived/missing references or newly invalid bounds
cause an explicit failure, not silent substitution.

Example (existing project, video, category and subject IDs):

```python
from dataclasses import replace
from src.annotation import BehaviourEventDraft
from src.services import BehaviourRevisionService
from src.database.connection import SessionLocal

with SessionLocal() as session:
    service = BehaviourRevisionService(session)
    draft = BehaviourEventDraft(project_id, video_id, walking_category_id,
                               10.0, 20.0, subject_id=subject_id)
    first = service.submit(draft, actor="researcher-01",
                           reason="Observed pedestrian walking")
    approved = service.review(project_id, video_id, first.event_id,
                              expected_revision=first.revision,
                              decision="approved", actor="researcher-02",
                              reason="Checked against source video")
    corrected = service.correct(project_id, video_id, first.event_id,
                                replace(draft, end_time=19.5),
                                expected_revision=approved.revision,
                                actor="researcher-01", reason="Corrected end time")
    assert corrected.after["validation_status"] == "pending"
    assert not service.is_training_eligible(project_id, video_id, first.event_id)
    session.commit()
```

For shared events, supply `MultiSubjectEventDraft` with the complete member
tuple and profile evidence where applicable.

## Persistence and compatibility

Migration `1270a1e00001` adds `behavioural_events.revision` (0 means legacy)
and the append-only `behaviour_event_revisions` table. Before and after JSONB
snapshots include the event's full editable state, captured location and
definition/evidence, participant IDs, status and version. The journal stores
actor, reason, action, optional restore source and database time. Database
triggers protect sequential history, current state, direct ordinary/membership
edits and deletes, and allow scoped profiled corrections only through the
revision transaction. The deferred trigger verifies current state against the
journal at commit, including membership changes. An empty downgrade is allowed;
a downgrade with managed history is refused.

This is an opt-in migration path, not a global rewrite. Existing events keep
revision 0 and prior status. The legacy creation/review APIs remain operable
for revision-0 records and do not enforce this new overlap policy. New GUI and
learning workflows should route all writes through the managed service and
adopt legacy rows deliberately. Legacy APIs cannot alter a managed event;
track split/merge, subject/track deletion and bulk operations that would
rewrite managed event content must be integrated with this contract in later
work. They fail closed instead of silently rewriting its audit history.
Deletion of a managed event (including cascading project/video deletion) is
intentionally blocked; no legal retention/deletion workflow is introduced.

Managed service writers for the same video serialize using a transaction-level
advisory lock, preventing two competing managed approvals from both passing
the conflict check. Old API writes remain outside that guarantee until adopted.
The lock persists until the outer transaction ends; keep those transactions
short. The local database is trusted: the scoped transaction setting is an
application integrity guard and not a security boundary against a privileged
SQL user. Actor authentication, roles, data retention and malicious administrator
resistance are outside this phase.

Only the current revision's approved status opens the training gate. A
historical entry's status describes its past state, not its current eligibility.
Legacy approved-event repository readers remain available; future dataset
construction must apply the managed current gate, version pinning, identity,
quality, consent and split checks. GUI editing and model training are not
implemented here.

## Commands

No new dependencies.

```powershell
python -m alembic current
python -m alembic upgrade head
python -m alembic check
python -m pytest tests/test_behaviour_validation.py tests/test_behaviour_revision_service.py -q
python -m pytest tests/ -q -rs
```

See [verification](verification/PHASE_12_7.md).
