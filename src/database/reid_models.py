"""Relational storage of local continuity candidates and researcher decisions."""
from datetime import datetime

from sqlalchemy import (
    BigInteger, CheckConstraint, DateTime, Float, ForeignKey, ForeignKeyConstraint,
    Index, String, UniqueConstraint, func,
)
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class ReIDReviewBatch(Base):
    __tablename__ = 'reid_review_batches'
    __table_args__ = (
        UniqueConstraint('id', 'tracking_run_id', name='uq_reid_batch_run_scope'),
        UniqueConstraint('tracking_run_id', 'fingerprint', name='uq_reid_batch_fingerprint'),
        CheckConstraint("fingerprint ~ '^[0-9a-f]{64}$'", name='ck_reid_batch_hash'),
        CheckConstraint("protocol = 'ubaas-local-continuity-v1'", name='ck_reid_batch_protocol'),
        CheckConstraint('first_frame >= 0 AND last_frame >= first_frame', name='ck_reid_batch_frame_range'),
        CheckConstraint("max_gap_seconds > 0 AND max_gap_seconds < 'Infinity'::double precision "
                        "AND max_distance_pixels > 0 AND max_distance_pixels < 'Infinity'::double precision",
                        name='ck_reid_batch_thresholds'),
        CheckConstraint('max_input_spans BETWEEN 1 AND 100000 AND max_pair_checks BETWEEN 1 AND 1000000 '
                        'AND max_candidates BETWEEN 1 AND 10000 AND max_events BETWEEN 1 AND 100000',
                        name='ck_reid_batch_limits'),
        CheckConstraint('unique_track_count >= 0 AND input_count >= unique_track_count '
                        'AND input_count <= max_input_spans AND eligible_count >= 0 '
                        'AND pair_checks >= eligible_count AND pair_checks <= max_pair_checks',
                        name='ck_reid_batch_counts'),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    tracking_run_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey('tracking_runs.id', ondelete='CASCADE'))
    fingerprint: Mapped[str] = mapped_column(String(64))
    protocol: Mapped[str] = mapped_column(String(64))
    first_frame: Mapped[int] = mapped_column(BigInteger)
    last_frame: Mapped[int] = mapped_column(BigInteger)
    max_gap_seconds: Mapped[float] = mapped_column(Float)
    max_distance_pixels: Mapped[float] = mapped_column(Float)
    max_input_spans: Mapped[int] = mapped_column(BigInteger)
    max_pair_checks: Mapped[int] = mapped_column(BigInteger)
    max_candidates: Mapped[int] = mapped_column(BigInteger)
    max_events: Mapped[int] = mapped_column(BigInteger)
    input_count: Mapped[int] = mapped_column(BigInteger)
    unique_track_count: Mapped[int] = mapped_column(BigInteger)
    pair_checks: Mapped[int] = mapped_column(BigInteger)
    eligible_count: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ReIDReviewCandidate(Base):
    __tablename__ = 'reid_review_candidates'
    __table_args__ = (
        ForeignKeyConstraint(['batch_id', 'tracking_run_id'],
                             ['reid_review_batches.id', 'reid_review_batches.tracking_run_id'],
                             name='fk_reid_candidate_batch_scope', ondelete='CASCADE'),
        ForeignKeyConstraint(['tracking_run_id', 'previous_tracker_id'],
                             ['tracking_proposals.run_id', 'tracking_proposals.tracker_id'],
                             name='fk_reid_candidate_previous_track',
                             deferrable=True, initially='DEFERRED'),
        ForeignKeyConstraint(['tracking_run_id', 'following_tracker_id'],
                             ['tracking_proposals.run_id', 'tracking_proposals.tracker_id'],
                             name='fk_reid_candidate_following_track',
                             deferrable=True, initially='DEFERRED'),
        UniqueConstraint('batch_id', 'rank', name='uq_reid_candidate_rank'),
        UniqueConstraint('batch_id', 'previous_tracker_id', 'following_tracker_id',
                         name='uq_reid_candidate_pair'),
        Index('ix_reid_candidate_previous', 'tracking_run_id', 'previous_tracker_id'),
        Index('ix_reid_candidate_following', 'tracking_run_id', 'following_tracker_id'),
        CheckConstraint("candidate_id ~ '^[0-9a-f]{64}$' AND rank > 0", name='ck_reid_candidate_key'),
        CheckConstraint('previous_tracker_id >= 0 AND following_tracker_id >= 0 '
                        'AND previous_tracker_id <> following_tracker_id', name='ck_reid_candidate_tracks'),
        CheckConstraint('previous_frame >= 0 AND following_frame > previous_frame',
                        name='ck_reid_candidate_frames'),
        CheckConstraint("previous_timestamp >= 0 AND following_timestamp > previous_timestamp "
                        "AND following_timestamp < 'Infinity'::double precision",
                        name='ck_reid_candidate_time'),
        CheckConstraint("previous_x >= 0 AND previous_x < 'Infinity'::double precision "
                        "AND previous_y >= 0 AND previous_y < 'Infinity'::double precision "
                        "AND following_x >= 0 AND following_x < 'Infinity'::double precision "
                        "AND following_y >= 0 AND following_y < 'Infinity'::double precision",
                        name='ck_reid_candidate_coordinates'),
        CheckConstraint("gap_seconds > 0 AND gap_seconds < 'Infinity'::double precision "
                        "AND distance_pixels >= 0 AND distance_pixels < 'Infinity'::double precision",
                        name='ck_reid_candidate_measurements'),
    )
    batch_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    candidate_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    tracking_run_id: Mapped[int] = mapped_column(BigInteger)
    rank: Mapped[int] = mapped_column(BigInteger)
    previous_tracker_id: Mapped[int] = mapped_column(BigInteger)
    following_tracker_id: Mapped[int] = mapped_column(BigInteger)
    previous_frame: Mapped[int] = mapped_column(BigInteger)
    following_frame: Mapped[int] = mapped_column(BigInteger)
    previous_timestamp: Mapped[float] = mapped_column(Float)
    following_timestamp: Mapped[float] = mapped_column(Float)
    previous_x: Mapped[float] = mapped_column(Float)
    previous_y: Mapped[float] = mapped_column(Float)
    following_x: Mapped[float] = mapped_column(Float)
    following_y: Mapped[float] = mapped_column(Float)
    gap_seconds: Mapped[float] = mapped_column(Float)
    distance_pixels: Mapped[float] = mapped_column(Float)


class ReIDReviewEvent(Base):
    __tablename__ = 'reid_review_events'
    __table_args__ = (
        ForeignKeyConstraint(['batch_id', 'candidate_id'],
                             ['reid_review_candidates.batch_id', 'reid_review_candidates.candidate_id'],
                             name='fk_reid_event_candidate', ondelete='CASCADE'),
        UniqueConstraint('batch_id', 'candidate_id', 'revision', name='uq_reid_event_revision'),
        CheckConstraint('sequence > 0 AND revision > 0', name='ck_reid_event_order'),
        CheckConstraint('length(trim(reviewer_id)) > 0 AND length(trim(reason)) > 0',
                        name='ck_reid_event_text'),
        CheckConstraint(
            "(previous_status = 'pending' AND ((action = 'approve' AND status = 'approved') OR "
            "(action = 'reject' AND status = 'rejected') OR "
            "(action = 'mark_uncertain' AND status = 'uncertain') OR "
            "(action = 'defer' AND status = 'deferred'))) OR "
            "(previous_status IN ('approved','rejected','uncertain','deferred') "
            "AND action = 'reopen' AND status = 'pending')",
            name='ck_reid_event_transition'),
    )
    batch_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    sequence: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    candidate_id: Mapped[str] = mapped_column(String(64))
    revision: Mapped[int] = mapped_column(BigInteger)
    reviewer_id: Mapped[str] = mapped_column(String(128))
    action: Mapped[str] = mapped_column(String(20))
    previous_status: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20))
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str] = mapped_column(String(2000))
