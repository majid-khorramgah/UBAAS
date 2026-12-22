"""Research trajectories, separate from raw tracker evidence.

The Track is the sole owner of video and current Subject identity.
Coordinates are in original image pixels, not projected ground units.
"""
from datetime import datetime

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, DateTime, Float, ForeignKey,
    String, UniqueConstraint, func, text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database.base import Base


class Trajectory(Base):
    __tablename__ = "trajectories"
    __table_args__ = (
        UniqueConstraint("track_id", name="uq_trajectory_track"),
        CheckConstraint("coordinate_system = 'image_pixel'", name="ck_trajectory_coordinate_system"),
        CheckConstraint("revision >= 1", name="ck_trajectory_revision"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    track_id: Mapped[int] = mapped_column(ForeignKey("tracks.id", ondelete="CASCADE"))
    coordinate_system: Mapped[str] = mapped_column(String(20), server_default="image_pixel")
    revision: Mapped[int] = mapped_column(BigInteger, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    track: Mapped["Track"] = relationship()
    points: Mapped[list["TrajectoryPoint"]] = relationship(
        back_populates="trajectory", order_by="TrajectoryPoint.frame_number",
        cascade="all, delete-orphan", passive_deletes=True,
    )


class TrajectoryPoint(Base):
    __tablename__ = "trajectory_points"
    __table_args__ = (
        UniqueConstraint("trajectory_id", "frame_number", name="uq_trajectory_point_frame"),
        CheckConstraint("frame_number >= 0 AND revision >= 1", name="ck_trajectory_point_frame_revision"),
        CheckConstraint(
            "timestamp >= 0 AND timestamp < 'Infinity'::float8 AND "
            "x >= 0 AND x < 'Infinity'::float8 AND y >= 0 AND y < 'Infinity'::float8",
            name="ck_trajectory_point_geometry",
        ),
        CheckConstraint("confidence IS NULL OR confidence BETWEEN 0 AND 1",
                        name="ck_trajectory_point_confidence"),
        CheckConstraint(
            "(source = 'manual' AND observation_id IS NULL AND box_revision_id IS NULL AND confidence IS NULL) OR "
            "(source = 'tracking_observation' AND observation_id IS NOT NULL AND box_revision_id IS NULL) OR "
            "(source = 'research_box' AND observation_id IS NULL AND box_revision_id IS NOT NULL AND confidence IS NULL)",
            name="ck_trajectory_point_source",
        ),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    trajectory_id: Mapped[int] = mapped_column(ForeignKey("trajectories.id", ondelete="CASCADE"))
    frame_number: Mapped[int] = mapped_column(BigInteger)
    timestamp: Mapped[float] = mapped_column(Float)
    x: Mapped[float] = mapped_column(Float)
    y: Mapped[float] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(24))
    # A deferred NO ACTION FK keeps the evidence available, but permits
    # whole-project deletion (both dependent and source rows are removed).
    observation_id: Mapped[int | None] = mapped_column(
        ForeignKey("tracking_observations.id", name="fk_trajectory_point_observation",
                   deferrable=True, initially="DEFERRED"), index=True
    )
    box_revision_id: Mapped[int | None] = mapped_column(
        ForeignKey("bounding_box_revisions.id", name="fk_trajectory_point_box_revision",
                   deferrable=True, initially="DEFERRED"), index=True
    )
    confidence: Mapped[float | None] = mapped_column(Float)
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    revision: Mapped[int] = mapped_column(BigInteger, server_default=text("1"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    trajectory: Mapped["Trajectory"] = relationship(back_populates="points")


from sqlalchemy.dialects.postgresql import JSONB


class TrajectoryPointRevision(Base):
    """Append-only service journal; evidence survives manual corrections."""
    __tablename__ = "trajectory_point_revisions"
    __table_args__ = (
        UniqueConstraint("point_id", "point_revision", name="uq_trajectory_point_history"),
        CheckConstraint("point_revision >= 1 AND trajectory_revision >= 1 AND track_revision >= 1",
                        name="ck_trajectory_history_revisions"),
        CheckConstraint("operation IN ('create','move','delete','restore','recover')", name="ck_trajectory_history_operation"),
        CheckConstraint("(operation = 'recover' AND recovered_from_revision IS NOT NULL AND recovered_from_revision >= 0 AND recovered_from_revision < trajectory_revision) OR "
                        "(operation <> 'recover' AND recovered_from_revision IS NULL)",
                        name="ck_trajectory_history_recovery"),
        CheckConstraint("(operation = 'create' AND before IS NULL AND point_revision = 1) OR "
                        "(operation <> 'create' AND before IS NOT NULL AND point_revision > 1)",
                        name="ck_trajectory_history_before"),
        CheckConstraint("jsonb_typeof(after) = 'object' AND (before IS NULL OR jsonb_typeof(before) = 'object')",
                        name="ck_trajectory_history_snapshot"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    point_id: Mapped[int] = mapped_column(ForeignKey("trajectory_points.id", ondelete="CASCADE"))
    point_revision: Mapped[int] = mapped_column(BigInteger)
    trajectory_revision: Mapped[int] = mapped_column(BigInteger)
    track_revision: Mapped[int] = mapped_column(BigInteger)
    operation: Mapped[str] = mapped_column(String(10))
    recovered_from_revision: Mapped[int | None] = mapped_column(BigInteger)
    before: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    after: Mapped[dict] = mapped_column(JSONB(none_as_null=True))
    observation_id: Mapped[int | None] = mapped_column(ForeignKey(
        "tracking_observations.id", name="fk_trajectory_history_observation",
        deferrable=True, initially="DEFERRED"))
    box_revision_id: Mapped[int | None] = mapped_column(ForeignKey(
        "bounding_box_revisions.id", name="fk_trajectory_history_box",
        deferrable=True, initially="DEFERRED"))
    reviewer_id: Mapped[str] = mapped_column(String(80))
    reason: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
