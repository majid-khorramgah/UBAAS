"""Transactional storage for local continuity review, not identity assignment."""
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from typing import Callable

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from src.database.models import (
    DetectionFrame, DetectionRun, ReIDReviewBatch, ReIDReviewCandidate, ReIDReviewEvent,
    TrackingFrame, TrackingObservationRecord, TrackingRun, Video,
)
from src.database.repositories.tracking_repository import TrackingRepository, TrackingRunNotFoundError
from src.reid import (
    CandidateBatch, CandidatePolicy, CandidateReviewQueue, ContinuityProposal,
    PersistedEvaluationProvenance,
    RankedContinuityProposal, ReviewCase, ReviewEvent, ReviewSummary,
    TrackEndpoint, TrackKey, TrackSpan, generate_continuity_candidates,
)


class ReIDPersistenceError(ValueError):
    """Stored evidence or requested persisted review scope is invalid."""


@dataclass(frozen=True)
class PersistedReviewSnapshot:
    batch_id: int
    tracking_run_id: int
    video_id: int
    first_frame: int
    last_frame: int
    fingerprint: str
    batch: CandidateBatch
    cases: tuple[ReviewCase, ...]
    history: tuple[ReviewEvent, ...]
    summary: ReviewSummary


@dataclass(frozen=True)
class PersistedEvaluationSource:
    """Stored batch plus current source endpoints, materialized in one transaction."""
    provenance: PersistedEvaluationProvenance
    batch: CandidateBatch
    spans: tuple[TrackSpan, ...]


def _integer(value, label, minimum=1, maximum=2**63-1):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ReIDPersistenceError(f'Invalid {label}')
    return value


def _policy(policy):
    if not isinstance(policy, CandidatePolicy):
        raise ReIDPersistenceError('Expected CandidatePolicy')
    _integer(policy.max_input_spans, 'input span budget', maximum=100000)
    _integer(policy.max_pair_checks, 'pair budget', maximum=1000000)
    _integer(policy.max_candidates, 'candidate capacity', maximum=10000)
    return policy


def _fingerprint(run_id, first_frame, last_frame, max_events, batch):
    body = {'tracking_run_id': run_id, 'first_frame': first_frame,
            'last_frame': last_frame, 'max_events': max_events, 'batch': asdict(batch)}
    return sha256(json.dumps(body, sort_keys=True, separators=(',', ':'),
                             ensure_ascii=True, allow_nan=False).encode('ascii')).hexdigest()


class ReIDPersistenceService:
    """One transaction per call, with database row locks and checked audit replay.

    The caller supplies a complete fixed-camera frame slice and authenticated
    reviewer identity. This service neither authenticates a caller nor edits
    research Track/Subject records. All review writes must go through this
    service to maintain the aggregate's invariants.
    """

    def __init__(self, session_factory: Callable[[], Session], *, max_frames: int = 10000):
        if not callable(session_factory):
            raise TypeError('session_factory must create a fresh Session')
        self._session_factory = session_factory
        self.max_frames = _integer(max_frames, 'frame budget', maximum=100000)

    @staticmethod
    def _source(session, run):
        if run is None or run.status != 'completed':
            raise ReIDPersistenceError('Existing completed tracking run required')
        source = session.get(DetectionRun, run.detection_run_id)
        if source is None or source.status != 'completed':
            raise ReIDPersistenceError('Completed source detection run required')
        return source

    @staticmethod
    def _collect(session, run, video_id, first_frame, last_frame, max_spans):
        """Stream stored frame metadata and direct detector-associated boxes.

        Outer join preserves empty frames for exact frame-coverage validation.
        Geometry matches the Phase 9.6 track-box bottom-centre convention.
        """
        frame, raw, obs = TrackingFrame, DetectionFrame, TrackingObservationRecord
        query = (
            select(raw.frame_index, raw.timestamp_seconds, raw.frame_width, raw.frame_height,
                   obs.tracker_id, obs.x1, obs.x2, obs.y2)
            .select_from(frame)
            .join(raw, raw.id == frame.detection_frame_id)
            .outerjoin(obs, and_(obs.frame_id == frame.id, obs.source == 'detection',
                                 func.lower(obs.class_name) == 'person'))
            .where(frame.run_id == run.id, raw.frame_index.between(first_frame, last_frame))
            .order_by(raw.frame_index, obs.tracker_id)
            .execution_options(yield_per=512)
        )
        spans = {}
        previous_index = previous_time = dimensions = None
        with session.execute(query) as rows:
            for index, time, width, height, tracker_id, x1, x2, y2 in rows:
                if previous_index != index:
                    expected = first_frame if previous_index is None else previous_index + run.frame_step
                    if index != expected or (previous_time is not None and time <= previous_time):
                        raise ReIDPersistenceError('Missing or nonchronological source frame in slice')
                    if dimensions is not None and dimensions != (width, height):
                        raise ReIDPersistenceError('Frame geometry changed in slice')
                    previous_index, previous_time, dimensions = index, time, (width, height)
                if tracker_id is None:
                    continue
                if x1 is None or x2 is None or y2 is None or x2 > width or y2 > height:
                    raise ReIDPersistenceError('Source track box is missing or outside frame')
                key = TrackKey(video_id, run.tracking_session_id, tracker_id)
                endpoint = TrackEndpoint(key, index, time, (x1+x2)/2, y2)
                if key in spans:
                    spans[key] = TrackSpan(spans[key].first, endpoint)
                else:
                    if len(spans) >= max_spans:
                        raise ReIDPersistenceError('Input span budget exceeded')
                    spans[key] = TrackSpan(endpoint, endpoint)
        if previous_index != last_frame:
            raise ReIDPersistenceError('Missing source frame at end of slice')
        return tuple(spans.values())

    def create_batch(self, tracking_run_id: int, *, first_frame: int, last_frame: int,
                     policy: CandidatePolicy, max_events: int = 100000) -> int:
        """Generate and persist one review batch atomically, or reuse exact content."""
        tracking_run_id = _integer(tracking_run_id, 'tracking run ID')
        first_frame = _integer(first_frame, 'first frame', minimum=0)
        last_frame = _integer(last_frame, 'last frame', minimum=first_frame)
        policy = _policy(policy)
        max_events = _integer(max_events, 'event budget', maximum=100000)
        with self._session_factory() as session, session.begin():
            # Serialize creations for this run and prevent service writers from
            # changing source state between collection and persistence.
            try:
                run = TrackingRepository(session).lock_run(tracking_run_id)
            except TrackingRunNotFoundError as exc:
                raise ReIDPersistenceError("Tracking run not found") from exc
            source = self._source(session, run)
            if ((last_frame-first_frame) % run.frame_step
                    or (last_frame-first_frame)//run.frame_step + 1 > self.max_frames):
                raise ReIDPersistenceError('Invalid frame step or slice exceeds frame budget')
            spans = self._collect(session, run, source.video_id, first_frame, last_frame,
                                  policy.max_input_spans)
            batch = generate_continuity_candidates(spans, policy)
            CandidateReviewQueue(batch, max_events=max_events)
            fingerprint = _fingerprint(run.id, first_frame, last_frame, max_events, batch)
            existing = session.scalar(select(ReIDReviewBatch.id).where(
                ReIDReviewBatch.tracking_run_id == run.id,
                ReIDReviewBatch.fingerprint == fingerprint))
            if existing is not None:
                # Validate the stored aggregate before returning an idempotent ID.
                self._restore(session, existing)
                return existing
            row = ReIDReviewBatch(
                tracking_run_id=run.id, fingerprint=fingerprint, protocol=batch.protocol,
                first_frame=first_frame, last_frame=last_frame, max_events=max_events,
                **asdict(policy), input_count=batch.input_count,
                unique_track_count=batch.unique_track_count, pair_checks=batch.pair_checks,
                eligible_count=batch.eligible_count,
            )
            session.add(row)
            session.flush()
            for candidate in batch.candidates:
                p = candidate.proposal
                a, b = p.previous, p.following
                session.add(ReIDReviewCandidate(
                    batch_id=row.id, tracking_run_id=run.id, candidate_id=candidate.candidate_id,
                    rank=candidate.rank, previous_tracker_id=a.key.tracker_id,
                    following_tracker_id=b.key.tracker_id, previous_frame=a.frame_index,
                    following_frame=b.frame_index, previous_timestamp=a.timestamp,
                    following_timestamp=b.timestamp, previous_x=a.x, previous_y=a.y,
                    following_x=b.x, following_y=b.y, gap_seconds=p.gap_seconds,
                    distance_pixels=p.distance_pixels,
                ))
            session.flush()
            return row.id

    def list_batches(self, tracking_run_id: int) -> tuple[int, ...]:
        tracking_run_id = _integer(tracking_run_id, 'tracking run ID')
        with self._session_factory() as session, session.begin():
            return tuple(session.scalars(select(ReIDReviewBatch.id).where(
                ReIDReviewBatch.tracking_run_id == tracking_run_id).order_by(ReIDReviewBatch.id)))

    @classmethod
    def _restore(cls, session, batch_id):
        """Lock aggregate, check original immutable evidence, replay all decisions."""
        batch_id = _integer(batch_id, 'batch ID')
        row = session.scalar(select(ReIDReviewBatch).where(ReIDReviewBatch.id == batch_id)
                             .with_for_update())
        if row is None:
            raise ReIDPersistenceError('Review batch not found')
        run = session.get(TrackingRun, row.tracking_run_id)
        source = cls._source(session, run)
        policy = _policy(CandidatePolicy(row.max_gap_seconds, row.max_distance_pixels,
                                         row.max_input_spans, row.max_pair_checks, row.max_candidates))
        candidates = []
        for c in session.scalars(select(ReIDReviewCandidate).where(
                ReIDReviewCandidate.batch_id == batch_id).order_by(ReIDReviewCandidate.rank)
                .limit(policy.max_candidates+1)):
            if (c.tracking_run_id != run.id
                    or not row.first_frame <= c.previous_frame < c.following_frame <= row.last_frame):
                raise ReIDPersistenceError('Candidate scope differs from persisted slice')
            a = TrackEndpoint(TrackKey(source.video_id, run.tracking_session_id, c.previous_tracker_id),
                              c.previous_frame, c.previous_timestamp, c.previous_x, c.previous_y)
            b = TrackEndpoint(TrackKey(source.video_id, run.tracking_session_id, c.following_tracker_id),
                              c.following_frame, c.following_timestamp, c.following_x, c.following_y)
            candidates.append(RankedContinuityProposal(c.candidate_id, c.rank,
                              ContinuityProposal(a, b, c.gap_seconds, c.distance_pixels)))
        batch = CandidateBatch(policy, tuple(candidates), row.input_count, row.unique_track_count,
                               row.pair_checks, row.eligible_count, row.protocol)
        if _fingerprint(run.id, row.first_frame, row.last_frame, row.max_events, batch) != row.fingerprint:
            raise ReIDPersistenceError('Persisted batch fingerprint mismatch')
        try:
            queue = CandidateReviewQueue(batch, max_events=row.max_events)
            for event in session.scalars(select(ReIDReviewEvent).where(
                    ReIDReviewEvent.batch_id == batch_id).order_by(ReIDReviewEvent.sequence)
                    .limit(row.max_events+1)):
                case = queue.review(event.candidate_id, event.action,
                                    reviewer_id=event.reviewer_id, reason=event.reason,
                                    reviewed_at=event.reviewed_at,
                                    expected_revision=event.revision-1)
                actual = case.latest_event
                if (actual.sequence != event.sequence or actual.revision != event.revision
                        or actual.previous_status != event.previous_status or actual.status != event.status
                        or actual.reviewer_id != event.reviewer_id or actual.reason != event.reason):
                    raise ReIDPersistenceError('Persisted audit event does not match replay')
        except (ValueError, KeyError) as exc:
            raise ReIDPersistenceError('Invalid stored review batch or audit history') from exc
        return row, source.video_id, queue

    def load(self, batch_id: int) -> PersistedReviewSnapshot:
        with self._session_factory() as session, session.begin():
            row, video_id, queue = self._restore(session, batch_id)
            return PersistedReviewSnapshot(row.id, row.tracking_run_id, video_id,
                                           row.first_frame, row.last_frame, row.fingerprint,
                                           queue.batch, queue.cases(), queue.history(), queue.summary())

    def load_evaluation_source(self, batch_id: int) -> PersistedEvaluationSource:
        """Read and validate review history and collect the complete source slice.

        The evaluation report builder must replay the candidate generator before
        using these endpoints. Run-then-batch lock order matches batch creation.
        Completed source data is immutable through the supported write services.
        """
        batch_id = _integer(batch_id, 'batch ID')
        with self._session_factory() as session, session.begin():
            run_id = session.scalar(select(ReIDReviewBatch.tracking_run_id).where(
                ReIDReviewBatch.id == batch_id))
            if run_id is None:
                raise ReIDPersistenceError('Review batch not found')
            try:
                run = TrackingRepository(session).lock_run(run_id)
            except TrackingRunNotFoundError as exc:
                raise ReIDPersistenceError('Tracking run not found') from exc
            row, video_id, queue = self._restore(session, batch_id)
            if row.tracking_run_id != run.id:
                raise ReIDPersistenceError('Review batch source changed')
            if (row.first_frame < 0 or row.last_frame < row.first_frame
                    or (row.last_frame-row.first_frame) % run.frame_step
                    or (row.last_frame-row.first_frame)//run.frame_step + 1 > self.max_frames):
                raise ReIDPersistenceError('Invalid frame step or slice exceeds frame budget')
            project_id = session.scalar(select(Video.project_id).where(Video.id == video_id))
            if project_id is None:
                raise ReIDPersistenceError('Source video not found')
            spans = self._collect(session, run, video_id, row.first_frame, row.last_frame,
                                  queue.batch.policy.max_input_spans)
            provenance = PersistedEvaluationProvenance(
                row.id, run.id, run.detection_run_id, project_id, video_id,
                run.tracking_session_id, row.first_frame, row.last_frame,
                run.frame_step, row.fingerprint)
            return PersistedEvaluationSource(provenance, queue.batch, spans)

    def review(self, batch_id: int, candidate_id: str, action, *, reviewer_id: str,
               reason: str, reviewed_at, expected_revision: int) -> ReviewCase:
        with self._session_factory() as session, session.begin():
            row, _, queue = self._restore(session, batch_id)
            case = queue.review(candidate_id, action, reviewer_id=reviewer_id, reason=reason,
                                reviewed_at=reviewed_at, expected_revision=expected_revision)
            event = case.latest_event
            session.add(ReIDReviewEvent(
                batch_id=row.id, sequence=event.sequence, candidate_id=event.candidate_id,
                revision=event.revision, reviewer_id=event.reviewer_id, action=event.action.value,
                previous_status=event.previous_status.value, status=event.status.value,
                reviewed_at=event.reviewed_at, reason=event.reason,
            ))
            session.flush()
            return case
