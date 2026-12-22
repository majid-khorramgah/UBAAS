"""Research geometry, separate from immutable detector/tracker observations."""
from datetime import datetime
from sqlalchemy import BigInteger, Integer, Float, Boolean, String, DateTime, ForeignKey, UniqueConstraint, CheckConstraint, func
from sqlalchemy.orm import Mapped, mapped_column
from src.database.base import Base


class ResearchBoundingBox(Base):
    __tablename__ = 'research_bounding_boxes'
    __table_args__ = (
        UniqueConstraint('track_id', 'frame_number', name='uq_research_box_track_frame'),
        CheckConstraint('frame_number >= 0 AND revision >= 1', name='ck_research_box_revision_frame'),
        CheckConstraint("timestamp >= 0 AND timestamp < 'Infinity'::float8 AND x1 >= 0 AND y1 >= 0 AND x2 > x1 AND y2 > y1 AND x2 < 'Infinity'::float8 AND y2 < 'Infinity'::float8", name='ck_research_box_geometry'),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    track_id: Mapped[int] = mapped_column(ForeignKey('tracks.id', ondelete='CASCADE'), index=True)
    frame_number: Mapped[int] = mapped_column(BigInteger)
    timestamp: Mapped[float] = mapped_column(Float)
    x1: Mapped[float] = mapped_column(Float)
    y1: Mapped[float] = mapped_column(Float)
    x2: Mapped[float] = mapped_column(Float)
    y2: Mapped[float] = mapped_column(Float)
    is_active: Mapped[bool] = mapped_column(Boolean)
    revision: Mapped[int] = mapped_column(BigInteger)


class BoundingBoxRevision(Base):
    __tablename__ = 'bounding_box_revisions'
    __table_args__ = (
        UniqueConstraint('box_id', 'revision', name='uq_box_history_revision'),
        CheckConstraint("revision >= 1 AND operation IN ('create','correct','delete','restore','undo','redo')", name='ck_box_history_operation'),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    box_id: Mapped[int] = mapped_column(ForeignKey('research_bounding_boxes.id', ondelete='CASCADE'), index=True)
    revision: Mapped[int] = mapped_column(BigInteger)
    operation: Mapped[str] = mapped_column(String(10))
    x1: Mapped[float] = mapped_column(Float)
    y1: Mapped[float] = mapped_column(Float)
    x2: Mapped[float] = mapped_column(Float)
    y2: Mapped[float] = mapped_column(Float)
    is_active: Mapped[bool] = mapped_column(Boolean)
    reviewer_id: Mapped[str] = mapped_column(String(80))
    reason: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
