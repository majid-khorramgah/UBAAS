"""Append-only research lifecycle and topology compensation journals."""
from datetime import datetime
from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from src.database.base import Base


class TrackLifecycleRevision(Base):
    __tablename__ = "track_lifecycle_revisions"
    __table_args__ = (
        UniqueConstraint("track_id", "track_revision", name="uq_lifecycle_revision"),
        CheckConstraint("track_revision >= 1 AND operation IN ('create','update','archive','restore','undo','redo')", name="ck_lifecycle_operation"),
        CheckConstraint("(operation IN ('undo','redo')) = (target_id IS NOT NULL)", name="ck_lifecycle_target"),
        CheckConstraint("length(btrim(reason)) > 0", name="ck_lifecycle_reason"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id", ondelete="CASCADE"))
    track_revision: Mapped[int] = mapped_column(BigInteger)
    operation: Mapped[str] = mapped_column(String(10))
    target_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("track_lifecycle_revisions.id", ondelete="CASCADE"))
    before: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    after: Mapped[dict] = mapped_column(JSONB)
    reviewer_id: Mapped[str | None] = mapped_column(String(80))
    reason: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TrackTopologyRevision(Base):
    __tablename__ = "track_topology_revisions"
    __table_args__ = (
        CheckConstraint("operation IN ('undo','redo') AND length(btrim(reviewer_id)) > 0 AND length(btrim(reason)) > 0", name="ck_topology_compensation"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    target_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("track_edit_operations.id", ondelete="CASCADE"), index=True)
    operation: Mapped[str] = mapped_column(String(4))
    before_revisions: Mapped[dict] = mapped_column(JSONB)
    after_revisions: Mapped[dict] = mapped_column(JSONB)
    reviewer_id: Mapped[str] = mapped_column(String(80))
    reason: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
