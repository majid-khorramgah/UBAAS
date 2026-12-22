# Phase 9.8 — PostgreSQL review persistence

This stage persists the local trajectory continuity review introduced in
Phases 9.6–9.7. It does not persist appearance embeddings or establish a
person's identity. The review workflow stays pseudonymous and source-scoped.

## Migration and compatibility

Revision `98c0a1e00001` follows `77c0a1e00001`. It creates three relational
tables and two candidate lookup indexes, without changing existing tables.
PostgreSQL and SQLAlchemy are already required. Take a normal project/database
backup before applying migrations to an important research database.

```powershell
python -m alembic current
python -m alembic upgrade head
python -m alembic check
```

The head should now be `98c0a1e00001`. The downgrade removes all three new
tables and their review data; do not downgrade a research database unless
that loss is intended and a verified backup exists. Upgrade/downgrade tests
were performed on disposable databases only.

## Tables

| Table | Purpose |
| --- | --- |
| reid_review_batches | Source tracking run, inclusive frame slice, protocol, policy, counts, fingerprint, audit limit and creation time |
| reid_review_candidates | Immutable rank, candidate ID, scoped algorithm track keys, endpoint frame/time/coordinates, measured time gap and pixel distance |
| reid_review_events | Ordered researcher decisions: candidate/revision, reviewer, reason, action, previous/new status and UTC review time |

The batch belongs to an existing tracking run, and the video/session are
resolved through that run and its detection source. Candidate rows reference
both algorithm tracking proposals through composite foreign keys scoped to
the same run; the candidate also belongs to the exact batch/run pair. Event
rows reference the exact batch/candidate pair. Check constraints enforce valid
ranges, distinct track IDs, increasing endpoint frames/times, nonempty
reviewer/reason, and valid event transitions. Unique constraints prevent
duplicate batch fingerprints within one run, candidate ranks/ordered pairs,
and event revisions. No core subject/track ID is assigned.

The new tables follow the existing project's deletion lifecycle: removing a
parent tracking run (or video/project) cascades to its review batches,
candidates and events. Removing a referenced tracking proposal alone is
blocked while the corresponding review candidate exists. There is no
standalone destructive review deletion method.

## Generate from stored tracking evidence

```python
from src.database.connection import SessionLocal
from src.reid import CandidatePolicy
from src.services import ReIDPersistenceService

service = ReIDPersistenceService(SessionLocal)
# Example values only: enter an existing completed tracking run and
# the actual first/last processed frame of a known fixed-camera slice.
# Thresholds must be chosen for the camera and research protocol.
batch_id = service.create_batch(
    tracking_run_id=run_id,
    first_frame=first_frame,
    last_frame=last_frame,
    policy=CandidatePolicy(max_gap_seconds=2.0, max_distance_pixels=20.0),
)
snapshot = service.load(batch_id)
print(batch_id, snapshot.summary, snapshot.batch.omitted_candidate_count)
print(service.list_batches(run_id))
```

A completed detection run and tracking run are required. The selected frame
range is inclusive and must contain every expected processed frame at the
configured tracking frame step. An empty detection frame is not considered
a missing frame. The service streams stored frame metadata and
detector-associated person track boxes, preserving zero-observation frames,
and collects first/last observed bottom-centres. It checks source frame order,
time and geometry and bounds the number of spans. Predicted and unobserved
positions are excluded. The service cannot infer camera cuts, location changes
or whether a track truly starts/ends at a slice boundary: the researcher must
supply an appropriate complete local camera slice. Distances are image pixels,
not ground-plane coordinates.

The service uses the existing 9.6 generator and 9.7 candidate validator. It
computes a SHA-256 fingerprint of the retained candidate evidence, policy,
counters, run/slice and audit limit. This is an integrity/deduplication check,
not a signature of the source media or a digest of every underlying
observation. Exact content generated again for the same run reuses the batch
ID and preserves all previous decisions. Different policy/slice/evidence
may create a distinct batch. Competing-proposal constraints are per batch;
there is no automatic cross-batch reconciliation.

The default service frame budget is 10,000 (configurable up to 100,000
processed frames). CandidatePolicy retains the earlier defaults (10,000
input spans, 100,000 pair checks and 1,000 output candidates); persistence
enforces upper bounds of 100,000 spans, 1,000,000 pair checks, 10,000 retained
candidates and 100,000 audit events (default). Exceeding budgets or missing
source frames fails atomically; candidate output truncation remains visible
in the batch counts. These are engineering resource limits.

## Persist explicit researcher decisions

```python
from datetime import datetime, timezone
from src.reid import ReviewAction, ReviewStatus

snapshot = service.load(batch_id)
pending = [case for case in snapshot.cases if case.status == ReviewStatus.PENDING]
# After a researcher actually selects and inspects a case in the future UI:
selected = pending[0]  # illustrative selection, not automatic approval
case = service.review(
    batch_id, selected.candidate.candidate_id, ReviewAction.APPROVE,
    reviewer_id=authenticated_researcher_id,
    reason=researcher_provided_reason,
    reviewed_at=datetime.now(timezone.utc),
    expected_revision=selected.revision,
)
```

The action must come from the researcher, not this example. All Phase 9.7
actions (approve, reject, mark_uncertain, defer, reopen) retain their meaning.
The provided reviewer identifier must come from a verified caller; this
service itself does not implement an authentication or authorization system.

Load and review lock the parent batch row using PostgreSQL FOR UPDATE,
reconstruct the immutable batch and check its fingerprint, validate candidate
evidence, and replay every stored event through CandidateReviewQueue to
rebuild the current status and revisions. A review persists one new event
inside the same transaction. There is no redundant status column to drift
out of sync with history. Concurrent callers of this service serialize by
batch row; stale expected revisions and competing approvals fail without
writing an event. Creation serializes via the source tracking run lock.
The default design uses PostgreSQL's normal READ COMMITTED isolation.

Repeated loading and editing replays the audit in bounded memory; this is
linear in retained candidates and audit events and holds a row lock for the
read/review transaction. Very large queues may require later performance
optimization. Returned snapshots, cases and histories are immutable. The
application service never edits or removes an existing decision, but database
administrators can modify/delete rows; the audit is not an independently
authenticated or cryptographically tamper-evident ledger. Replay rejects
inconsistent sequences and transitions, not all possible direct privileged
changes. Use the service for all review writes and normal database access
controls/backups for operational protection.

No actual manual identity linking, subject creation, biometric embedding
storage, GUI, authentication layer, or research accuracy validation is part of
this stage. Next: Phase 9.9 — Re-ID Evaluation.


## Phase 9.9.8: Evaluation source

`ReIDPersistenceService.load_evaluation_source(batch_id)` validates stored
queue evidence/audit history, reads the source frame slice within the same
transaction and returns immutable current endpoints, batch and source
provenance. Use `ReIDEvaluationService` to require exact candidate replay
and compute independent research metrics. The existing batch fingerprint
does not prove every original observation was unchanged. See
[REID_EVALUATION_SERVICE.md](REID_EVALUATION_SERVICE.md).
