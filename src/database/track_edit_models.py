"""Approved research Track topology changes and event-link provenance."""
from datetime import datetime

from sqlalchemy import (
    BigInteger, CheckConstraint, DateTime, Float, ForeignKey, Index,
    String, UniqueConstraint, func,
)
from sqlalchemy.orm import Mapped, mapped_column

from src.database.base import Base


class TrackEditOperation(Base):
    __tablename__ = "track_edit_operations"
    __table_args__ = (
        CheckConstraint(
            "(operation = 'split' AND source_second_id IS NULL AND source_second_revision IS NULL "
            "AND result_second_id IS NOT NULL AND result_second_code IS NOT NULL "
            "AND split_time IS NOT NULL AND split_time > start_time AND split_time < end_time "
            "AND merge_gap IS NULL AND max_gap_seconds IS NULL) OR "
            "(operation = 'merge' AND source_second_id IS NOT NULL AND source_second_revision IS NOT NULL "
            "AND result_second_id IS NULL AND result_second_code IS NULL AND split_time IS NULL "
            "AND merge_gap IS NOT NULL AND max_gap_seconds IS NOT NULL "
            "AND merge_gap >= 0 AND max_gap_seconds >= merge_gap AND max_gap_seconds < 'Infinity'::float8)",
            name="ck_track_edit_shape",
        ),
        CheckConstraint(
            "source_first_id <> result_first_id AND "
            "(source_second_id IS NULL OR (source_second_id <> source_first_id AND source_second_id <> result_first_id)) AND "
            "(result_second_id IS NULL OR (result_second_id <> source_first_id AND result_second_id <> result_first_id))",
            name="ck_track_edit_distinct_tracks",
        ),
        CheckConstraint(
            "source_first_revision >= 2 AND (source_second_revision IS NULL OR source_second_revision >= 2) "
            "AND (subject_id IS NULL OR subject_id > 0) AND moved_event_count >= 0 AND moved_event_count <= 10000",
            name="ck_track_edit_counters",
        ),
        CheckConstraint(
            "start_time >= 0 AND start_time < end_time AND end_time < 'Infinity'::float8",
            name="ck_track_edit_interval",
        ),
        CheckConstraint(
            "length(btrim(reviewer_id)) > 0 AND length(btrim(reason)) > 0 "
            "AND length(btrim(result_first_code)) > 0 "
            "AND (result_second_code IS NULL OR length(btrim(result_second_code)) > 0)",
            name="ck_track_edit_text",
        ),
        Index("ix_track_edit_video_id", "video_id", "id"),
        Index("ix_track_edit_source_first", "source_first_id"),
        Index("ix_track_edit_source_second", "source_second_id"),
        Index("ix_track_edit_result_first", "result_first_id"),
        Index("ix_track_edit_result_second", "result_second_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"))
    operation: Mapped[str] = mapped_column(String(10))
    source_first_id: Mapped[int] = mapped_column(ForeignKey("tracks.id", ondelete="CASCADE"))
    source_second_id: Mapped[int | None] = mapped_column(ForeignKey("tracks.id", ondelete="CASCADE"))
    source_first_revision: Mapped[int] = mapped_column(BigInteger)
    source_second_revision: Mapped[int | None] = mapped_column(BigInteger)
    result_first_id: Mapped[int] = mapped_column(ForeignKey("tracks.id", ondelete="CASCADE"))
    result_second_id: Mapped[int | None] = mapped_column(ForeignKey("tracks.id", ondelete="CASCADE"))
    result_first_code: Mapped[str] = mapped_column(String(50))
    result_second_code: Mapped[str | None] = mapped_column(String(50))
    subject_id: Mapped[int | None]  # historical pseudonymous subject ID
    start_time: Mapped[float] = mapped_column(Float)
    end_time: Mapped[float] = mapped_column(Float)
    split_time: Mapped[float | None] = mapped_column(Float)
    merge_gap: Mapped[float | None] = mapped_column(Float)
    max_gap_seconds: Mapped[float | None] = mapped_column(Float)
    moved_event_count: Mapped[int]
    reviewer_id: Mapped[str] = mapped_column(String(80))
    reason: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TrackEditEventMove(Base):
    __tablename__ = "track_edit_event_moves"
    __table_args__ = (
        UniqueConstraint("operation_id", "event_id", name="uq_track_edit_event_move"),
        CheckConstraint(
            "event_id > 0 AND previous_track_id > 0 AND new_track_id > 0 AND previous_track_id <> new_track_id",
            name="ck_track_edit_event_move",
        ),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    operation_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("track_edit_operations.id", ondelete="CASCADE"))
    # Preserve these historical IDs even if a later independent annotation edit deletes the event.
    event_id: Mapped[int]
    previous_track_id: Mapped[int]
    new_track_id: Mapped[int]
