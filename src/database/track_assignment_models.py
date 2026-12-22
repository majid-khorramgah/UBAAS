"""Narrow approval journal for explicit researcher Track/Subject changes."""
from datetime import datetime

from sqlalchemy import (
    BigInteger, CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint, func,
)
from sqlalchemy.orm import Mapped, mapped_column

from src.database.base import Base


class TrackAssignmentDecision(Base):
    __tablename__ = "track_assignment_decisions"
    __table_args__ = (
        UniqueConstraint("track_id", "track_revision", name="uq_track_assignment_revision"),
        Index("ix_track_assignment_previous_subject", "previous_subject_id"),
        Index("ix_track_assignment_new_subject", "new_subject_id"),
        CheckConstraint("track_revision >= 2", name="ck_track_assignment_revision"),
        CheckConstraint(
            "(previous_subject_id IS NULL OR previous_subject_id > 0) AND "
            "(new_subject_id IS NULL OR new_subject_id > 0)",
            name="ck_track_assignment_subject_ids",
        ),
        CheckConstraint(
            "(operation = 'assign' AND previous_subject_id IS NULL AND new_subject_id IS NOT NULL) OR "
            "(operation = 'reassign' AND previous_subject_id IS NOT NULL AND new_subject_id IS NOT NULL "
            "AND previous_subject_id <> new_subject_id) OR "
            "(operation = 'detach' AND previous_subject_id IS NOT NULL AND new_subject_id IS NULL)",
            name="ck_track_assignment_transition",
        ),
        CheckConstraint(
            "length(btrim(reviewer_id)) > 0 AND length(btrim(reason)) > 0",
            name="ck_track_assignment_approval_text",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id", ondelete="CASCADE"))
    track_revision: Mapped[int] = mapped_column(BigInteger)
    # Historical numeric IDs, deliberately not mutable FK SET NULL references.
    previous_subject_id: Mapped[int | None]
    new_subject_id: Mapped[int | None]
    operation: Mapped[str] = mapped_column(String(10))
    reviewer_id: Mapped[str] = mapped_column(String(80))
    reason: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
