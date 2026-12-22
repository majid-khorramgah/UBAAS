"""Single-worker, in-memory researcher review of local continuity evidence.

Approval records a review decision only. No track, subject, media, model or
database is modified. Persistence/authentication are later milestones.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import StrEnum
from math import isfinite

from .candidate_batch import (
    CandidateBatch, CandidatePolicy, CONTINUITY_CANDIDATE_PROTOCOL,
    RankedContinuityProposal, TrackSpan, _candidate_id,
)
from .candidates import ContinuityProposal, propose_continuity


class ReviewStatus(StrEnum):
    PENDING = 'pending'
    APPROVED = 'approved'
    REJECTED = 'rejected'
    UNCERTAIN = 'uncertain'
    DEFERRED = 'deferred'


class ReviewAction(StrEnum):
    APPROVE = 'approve'
    REJECT = 'reject'
    MARK_UNCERTAIN = 'mark_uncertain'
    DEFER = 'defer'
    REOPEN = 'reopen'


class ReviewConflictError(ValueError):
    """Stale revision, disallowed transition or conflicting accepted proposal."""


@dataclass(frozen=True)
class ReviewEvent:
    sequence: int
    candidate_id: str
    revision: int
    reviewer_id: str
    action: ReviewAction
    previous_status: ReviewStatus
    status: ReviewStatus
    reviewed_at: datetime
    reason: str


@dataclass(frozen=True)
class ReviewCase:
    candidate: RankedContinuityProposal
    status: ReviewStatus = ReviewStatus.PENDING
    revision: int = 0
    latest_event: ReviewEvent | None = None


@dataclass(frozen=True)
class ReviewSummary:
    pending: int
    approved: int
    rejected: int
    uncertain: int
    deferred: int

    @property
    def total(self):
        return self.pending + self.approved + self.rejected + self.uncertain + self.deferred


_TARGETS = {
    ReviewAction.APPROVE: ReviewStatus.APPROVED,
    ReviewAction.REJECT: ReviewStatus.REJECTED,
    ReviewAction.MARK_UNCERTAIN: ReviewStatus.UNCERTAIN,
    ReviewAction.DEFER: ReviewStatus.DEFERRED,
    ReviewAction.REOPEN: ReviewStatus.PENDING,
}


def _text(value, label, maximum):
    if (not isinstance(value, str) or not value.strip()
            or len(value.strip()) > maximum or '\x00' in value):
        raise ValueError(f'{label} must be nonempty text of at most {maximum} characters')
    return value.strip()


def _timestamp(value):
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError('Review timestamp must be timezone-aware')
    return value.astimezone(timezone.utc)


def _validate_batch(batch):
    if (not isinstance(batch, CandidateBatch) or not isinstance(batch.policy, CandidatePolicy)
            or batch.protocol != CONTINUITY_CANDIDATE_PROTOCOL
            or not isinstance(batch.candidates, tuple)):
        raise ValueError('Expected a supported immutable CandidateBatch')
    counts = (batch.input_count, batch.unique_track_count, batch.pair_checks, batch.eligible_count)
    if any(type(n) is not int or n < 0 for n in counts):
        raise ValueError('Invalid batch counters')
    if (not batch.unique_track_count <= batch.input_count <= batch.policy.max_input_spans
            or not batch.eligible_count <= batch.pair_checks <= batch.policy.max_pair_checks
            or batch.pair_checks > batch.unique_track_count * (batch.unique_track_count - 1) // 2
            or len(batch.candidates) != min(batch.eligible_count, batch.policy.max_candidates)):
        raise ValueError('Inconsistent batch counters')
    seen, known_tracks, pairs = set(), set(), set()
    first, last = {}, {}
    scope = last_order = None
    for rank, row in enumerate(batch.candidates, 1):
        if (not isinstance(row, RankedContinuityProposal) or type(row.rank) is not int
                or row.rank != rank or not isinstance(row.proposal, ContinuityProposal)):
            raise ValueError('Invalid ranked candidate')
        p = row.proposal
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not isfinite(v)
               for v in (p.gap_seconds, p.distance_pixels)):
            raise ValueError('Invalid candidate measurements')
        # Regenerate from original policy; never trust a pre-filled status or score.
        expected = propose_continuity(p.previous, p.following,
                                      max_gap_seconds=batch.policy.max_gap_seconds,
                                      max_distance_pixels=batch.policy.max_distance_pixels)
        if expected is None or expected != p or row.candidate_id != _candidate_id(expected):
            raise ValueError('Candidate evidence, status or ID does not match its policy')
        if row.candidate_id in seen:
            raise ValueError('Duplicate candidate ID')
        seen.add(row.candidate_id)
        a, b = p.previous.key, p.following.key
        if (a, b) in pairs:
            raise ValueError('Duplicate ordered track pair')
        pairs.add((a, b))
        if (a in last and last[a] != p.previous) or (b in first and first[b] != p.following):
            raise ValueError('Inconsistent endpoint evidence across proposals')
        last[a], first[b] = p.previous, p.following
        known_tracks.update((a, b))
        current_scope = a.video_id, a.tracking_session_id
        if scope is None:
            scope = current_scope
        elif current_scope != scope:
            raise ValueError('Review batch must use one video/session')
        order = p.gap_seconds, p.distance_pixels, a.tracker_id, b.tracker_id
        if last_order is not None and order <= last_order:
            raise ValueError('Inconsistent candidate ranking')
        last_order = order
    for key in first.keys() & last.keys():
        TrackSpan(first[key], last[key])
    if len(known_tracks) > batch.unique_track_count:
        raise ValueError('Inconsistent unique track count')


class CandidateReviewQueue:
    """A bounded review queue for exactly one immutable candidate batch.

    Callers supply authenticated researcher identifiers and timezone-aware
    timestamps; this class does not authenticate users. Expected revisions
    prevent stale decisions in this single-worker component. Decisions can
    only be replaced through a separately logged REOPEN action.
    """

    def __init__(self, batch: CandidateBatch, *, max_events: int = 100000):
        _validate_batch(batch)
        if type(max_events) is not int or max_events < 1:
            raise ValueError('max_events must be a positive integer')
        self._batch = batch
        self._max_events = max_events
        self._cases = {c.candidate_id: ReviewCase(c) for c in batch.candidates}
        self._events: list[ReviewEvent] = []
        self._history = {c.candidate_id: [] for c in batch.candidates}
        self._approved_sources = {}
        self._approved_destinations = {}

    @property
    def batch(self) -> CandidateBatch:
        return self._batch

    def get(self, candidate_id: str) -> ReviewCase:
        if not isinstance(candidate_id, str) or candidate_id not in self._cases:
            raise KeyError('Unknown candidate ID')
        return self._cases[candidate_id]

    def cases(self, status: ReviewStatus | str | None = None) -> tuple[ReviewCase, ...]:
        selected = None if status is None else ReviewStatus(status)
        return tuple(c for c in self._cases.values() if selected is None or c.status == selected)

    def summary(self) -> ReviewSummary:
        counts = {s: 0 for s in ReviewStatus}
        for c in self._cases.values():
            counts[c.status] += 1
        return ReviewSummary(**{s.value: n for s, n in counts.items()})

    def history(self, candidate_id: str | None = None) -> tuple[ReviewEvent, ...]:
        if candidate_id is None:
            return tuple(self._events)
        self.get(candidate_id)
        return tuple(self._history[candidate_id])

    def review(self, candidate_id: str, action: ReviewAction | str, *,
               reviewer_id: str, reason: str, reviewed_at: datetime,
               expected_revision: int) -> ReviewCase:
        """Record one explicit decision or reopening; no identity mutation."""
        case = self.get(candidate_id)
        action = ReviewAction(action)
        reviewer_id = _text(reviewer_id, 'Reviewer ID', 128)
        reason = _text(reason, 'Review reason', 2000)
        reviewed_at = _timestamp(reviewed_at)
        if type(expected_revision) is not int or expected_revision < 0:
            raise ValueError('Expected revision must be a nonnegative integer')
        if expected_revision != case.revision:
            raise ReviewConflictError('Stale candidate revision')
        is_pending = case.status == ReviewStatus.PENDING
        if ((is_pending and action == ReviewAction.REOPEN)
                or (not is_pending and action != ReviewAction.REOPEN)):
            raise ReviewConflictError('Pending items require a decision; reviewed items require reopening')
        if self._events and reviewed_at < self._events[-1].reviewed_at:
            raise ValueError('Review timestamp precedes the last audit event')
        if len(self._events) >= self._max_events:
            raise ValueError('Review audit event limit reached; no decision recorded')
        p = case.candidate.proposal
        a, b = p.previous.key, p.following.key
        if action == ReviewAction.APPROVE and (a in self._approved_sources or b in self._approved_destinations):
            raise ReviewConflictError('Competing approved proposal; reopen it before approving another')

        event = ReviewEvent(len(self._events) + 1, candidate_id, case.revision + 1,
                            reviewer_id, action, case.status, _TARGETS[action],
                            reviewed_at, reason)
        result = ReviewCase(case.candidate, event.status, event.revision, event)
        if case.status == ReviewStatus.APPROVED:
            del self._approved_sources[a]
            del self._approved_destinations[b]
        if event.status == ReviewStatus.APPROVED:
            self._approved_sources[a] = candidate_id
            self._approved_destinations[b] = candidate_id
        self._cases[candidate_id] = result
        self._events.append(event)
        self._history[candidate_id].append(event)
        return result
