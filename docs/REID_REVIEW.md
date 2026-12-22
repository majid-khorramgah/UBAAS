# Phase 9.7 — Human-in-the-loop local continuity review

This stage adds a single-worker, in-memory reviewer workflow for the
`CandidateBatch` returned by phase 9.6. Proposals concern the continuity of
local trajectory fragments in one video/tracking-session slice. The reviewer
decision does not assign or merge track/subject identities. In particular,
approval means a researcher accepted a specific local continuity proposal
for later use; it does not establish a person's identity, change any
database record, or authorize automatic linking.

## Workflow

```python
from datetime import datetime, timezone
from src.reid import CandidateReviewQueue, ReviewAction, ReviewStatus

# batch: output from generate_continuity_candidates in Phase 9.6.
queue = CandidateReviewQueue(batch)
pending = queue.cases(ReviewStatus.PENDING)
if pending:
    selected = pending[0]
    # The following action is issued ONLY after an actual researcher has
    # inspected the original evidence and explicitly chosen a decision.
    # Supply the real reviewer identifier and their rationale.
    queue.review(
        selected.candidate.candidate_id, ReviewAction.APPROVE,
        reviewer_id=researcher_id,
        reason=researcher_reason,
        reviewed_at=datetime.now(timezone.utc),
        expected_revision=selected.revision,
    )
print(queue.summary())
```

Do not use the example to automatically approve all proposals. The reviewed
choice must come from the researcher; the application layer is responsible
for verified reviewer identity and real user input.

| Current status | Allowed action | Resulting status |
| --- | --- | --- |
| pending | approve | approved |
| pending | reject | rejected |
| pending | mark_uncertain | uncertain |
| pending | defer | deferred |
| approved/rejected/uncertain/deferred | reopen | pending |

A decision cannot be replaced in place. To correct an earlier decision,
record a separate `reopen` action with a reason, then record a new decision
against the updated revision. Deferral and uncertainty are not rejection or
approval. Pending cases remain in original rank order; other states are
available with `cases(status)`. `summary()` counts all retained cases, not
omitted candidates from a truncated batch.

## Evidence integrity

On construction the queue checks the batch protocol, immutable tuple,
count consistency and cap, sequential ranks and deterministic ordering,
a single video/session, duplicate candidate IDs and ordered track pairs,
consistent endpoints across proposals and chronological spans. Each candidate
is regenerated from its endpoints and original candidate policy; measured
gap/distance, pending status and deterministic candidate ID must match.
This validates the shape and internal consistency of submitted evidence,
not the truth of camera provenance or the correctness of the actual tracks.
The queue only reviews the retained batch; omitted candidates are not silently
considered rejected or approved.

Each review call requires a known candidate ID, a recognized action,
nonempty reviewer ID (128 characters maximum), a nonempty reason (2,000
characters maximum), timezone-aware timestamp, and the expected nonnegative
candidate revision. Times are normalized to UTC and cannot precede the
last event in the queue. Equal UTC times are allowed; sequence numbers
provide deterministic audit order. Stale revisions and illegal transitions
raise `ReviewConflictError` without recording a decision.

To avoid contradictory approvals, a source track may have at most one
approved outgoing continuity proposal and a destination track may have at
most one approved incoming proposal in the queue. This is a local review
constraint rather than identity matching. A researcher may reopen the
existing approval before choosing a competing alternative. Competing
pending proposals are never automatically rejected, approved or merged.
An A-to-B and B-to-C chain can be reviewed independently without assigning
any shared identity.

## Immutable audit

`get(candidate_id)` returns the current immutable `ReviewCase`; historical
snapshots remain unchanged after review. `history()` returns an immutable
sequence of `ReviewEvent` records, or history for one candidate if its ID
is supplied. Each event records the global sequence number, candidate ID,
candidate revision, reviewer ID, explicit action, previous and resulting
status, UTC timestamp and reason. The default audit capacity is 100,000
events; exceeding it fails without discarding any event or applying a partial
decision. The limit is an engineering default, not a research threshold.

Review events are append-only inside the lifetime of this queue. They are
not persistent, cryptographically tamper-evident or independently
authenticated. The caller must not treat a supplied reviewer ID as proof
of authentication. This class is single-worker and does not implement
multi-process or database concurrency. Durable storage, transactions,
reviewer authorization, project integration, recovery after restart and
the PySide6 review interface are future work. No database migration,
model weights, requirements change or automatic identity linking is added
in Phase 9.7.

See `docs/verification/PHASE_9_7.md` and the synthetic
`docs/verification/phase_9_7_review_example.json` for verification evidence.
