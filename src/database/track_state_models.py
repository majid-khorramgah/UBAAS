"""Append-only researcher decisions over inclusive time intervals."""
from datetime import datetime
from sqlalchemy import BigInteger, Float, String, DateTime, ForeignKey, CheckConstraint, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column
from src.database.base import Base


class ResearchTrackState(Base):
    __tablename__ = 'research_track_states'
    __table_args__ = (
        UniqueConstraint('track_id', 'track_revision', name='uq_research_state_revision'),
        CheckConstraint('track_revision >= 1 AND start_time >= 0 AND end_time >= start_time', name='ck_research_state_interval'),
        CheckConstraint("(dimension = 'visibility' AND state IN ('visible','partially_occluded','fully_occluded','lost','unknown')) OR (dimension = 'identity' AND state IN ('uncertain','confirmed','unknown'))", name='ck_research_state_value'),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    track_id: Mapped[int] = mapped_column(ForeignKey('tracks.id', ondelete='CASCADE'), index=True)
    track_revision: Mapped[int] = mapped_column(BigInteger)
    start_time: Mapped[float] = mapped_column(Float)
    end_time: Mapped[float] = mapped_column(Float)
    dimension: Mapped[str] = mapped_column(String(12))
    state: Mapped[str] = mapped_column(String(24))
    reviewer_id: Mapped[str] = mapped_column(String(80))
    reason: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TrackStateRevision(Base):
    """Compensating decisions; original interval rows remain immutable."""
    __tablename__ = 'track_state_revisions'
    __table_args__ = (
        UniqueConstraint('track_id', 'track_revision', name='uq_state_compensation_revision'),
        CheckConstraint("track_revision >= 1 AND operation IN ('undo','redo')", name='ck_state_compensation_operation'),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    track_id: Mapped[int] = mapped_column(ForeignKey('tracks.id', ondelete='CASCADE'), index=True)
    track_revision: Mapped[int] = mapped_column(BigInteger)
    target_id: Mapped[int] = mapped_column(ForeignKey('research_track_states.id', ondelete='CASCADE'))
    operation: Mapped[str] = mapped_column(String(4))
    reviewer_id: Mapped[str] = mapped_column(String(80))
    reason: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
