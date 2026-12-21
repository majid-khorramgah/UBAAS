"""Raw, session-scoped tracking proposals; never researcher-approved identity."""
from datetime import datetime

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, DateTime, Float, ForeignKey,
    ForeignKeyConstraint, Index, Integer, String, UniqueConstraint, func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from src.database.base import Base


class TrackingRun(Base):
    __tablename__ = "tracking_runs"
    __table_args__ = (
        UniqueConstraint("id", "detection_run_id", name="uq_tracking_run_source"),
        UniqueConstraint("tracking_session_id", name="uq_tracking_run_session"),
        CheckConstraint("length(trim(tracking_session_id)) > 0", name="ck_tracking_session"),
        CheckConstraint("length(trim(tracker_name)) > 0", name="ck_tracking_name"),
        CheckConstraint("length(trim(backend_version)) > 0", name="ck_tracking_version"),
        CheckConstraint("jsonb_typeof(configuration) = 'object'", name="ck_tracking_config"),
        CheckConstraint("frame_step > 0", name="ck_tracking_step"),
        CheckConstraint("status IN ('running','completed','failed','cancelled')", name="ck_tracking_status"),
        CheckConstraint(
            "(status = 'running' AND finished_at IS NULL) OR "
            "(status <> 'running' AND finished_at IS NOT NULL AND finished_at >= started_at)",
            name="ck_tracking_run_dates",
        ),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    detection_run_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("detection_runs.id", ondelete="CASCADE"), index=True,
    )
    tracking_session_id: Mapped[str] = mapped_column(String(128))
    tracker_name: Mapped[str] = mapped_column(String(100))
    backend_version: Mapped[str] = mapped_column(String(100))
    configuration: Mapped[dict] = mapped_column(JSONB)
    frame_step: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(20), server_default="running")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TrackingFrame(Base):
    __tablename__ = "tracking_frames"
    __table_args__ = (
        ForeignKeyConstraint(
            ["run_id", "detection_run_id"], ["tracking_runs.id", "tracking_runs.detection_run_id"],
            name="fk_tracking_frame_run_source", ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["detection_frame_id", "detection_run_id"],
            ["detection_frames.id", "detection_frames.run_id"],
            name="fk_tracking_frame_detection_source", deferrable=True, initially="DEFERRED",
        ),
        UniqueConstraint("run_id", "detection_frame_id", name="uq_tracking_frame_source"),
        UniqueConstraint("id", "run_id", "detection_frame_id", name="uq_tracking_frame_scope"),
        CheckConstraint("processing_time_ms >= 0 AND processing_time_ms < 'Infinity'::double precision",
                        name="ck_tracking_frame_time"),
        Index("ix_tracking_frames_detection_id", "detection_frame_id"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    run_id: Mapped[int] = mapped_column(BigInteger)
    detection_run_id: Mapped[int] = mapped_column(BigInteger)
    detection_frame_id: Mapped[int] = mapped_column(BigInteger)
    processing_time_ms: Mapped[float] = mapped_column(Float)


class TrackingProposal(Base):
    """Algorithm identity scoped by (run_id, tracker_id), not Track/Subject."""
    __tablename__ = "tracking_proposals"
    __table_args__ = (
        CheckConstraint("tracker_id >= 0", name="ck_tracking_proposal_id"),
        CheckConstraint("state IN ('tentative','tracked','lost','removed')", name="ck_tracking_proposal_state"),
        CheckConstraint("class_id >= 0 AND length(trim(class_name)) > 0", name="ck_tracking_proposal_class"),
    )
    run_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("tracking_runs.id", ondelete="CASCADE"), primary_key=True,
    )
    tracker_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    state: Mapped[str] = mapped_column(String(20))
    class_id: Mapped[int] = mapped_column(Integer)
    class_name: Mapped[str] = mapped_column(String(150))


class TrackingObservationRecord(Base):
    """One algorithm observation, with an optional actual transition."""
    __tablename__ = "tracking_observations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["frame_id", "run_id", "detection_frame_id"],
            ["tracking_frames.id", "tracking_frames.run_id", "tracking_frames.detection_frame_id"],
            name="fk_tracking_observation_frame_scope", ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["run_id", "tracker_id"], ["tracking_proposals.run_id", "tracking_proposals.tracker_id"],
            name="fk_tracking_observation_proposal", ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["detection_frame_id", "detection_index"], ["detections.frame_id", "detections.detection_index"],
            name="fk_tracking_observation_detection", deferrable=True, initially="DEFERRED",
        ),
        UniqueConstraint("frame_id", "tracker_id", name="uq_tracking_observation_track"),
        UniqueConstraint("frame_id", "detection_index", name="uq_tracking_observation_detection"),
        Index("ix_tracking_observations_track", "run_id", "tracker_id", "frame_id"),
        Index("ix_tracking_observations_detection", "detection_frame_id", "detection_index"),
        CheckConstraint("tracker_id >= 0 AND class_id >= 0 AND length(trim(class_name)) > 0",
                        name="ck_tracking_observation_class"),
        CheckConstraint("state IN ('tentative','tracked','lost','removed')", name="ck_tracking_observation_state"),
        CheckConstraint("visibility IN ('visible','occluded','lost','unknown')", name="ck_tracking_visibility"),
        CheckConstraint("source IN ('detection','predicted','unobserved')", name="ck_tracking_source"),
        CheckConstraint("tracking_confidence IS NULL OR tracking_confidence BETWEEN 0 AND 1",
                        name="ck_tracking_confidence"),
        CheckConstraint(
            "(x1 IS NULL AND y1 IS NULL AND x2 IS NULL AND y2 IS NULL) OR "
            "(x1 IS NOT NULL AND y1 IS NOT NULL AND x2 IS NOT NULL AND y2 IS NOT NULL "
            "AND x1 >= 0 AND y1 >= 0 AND x2 > x1 AND y2 > y1 "
            "AND x2 < 'Infinity'::double precision AND y2 < 'Infinity'::double precision)",
            name="ck_tracking_geometry",
        ),
        CheckConstraint(
            "(source = 'detection' AND detection_index IS NOT NULL AND detection_index >= 0 "
            "AND detection_confidence IS NOT NULL AND detection_confidence BETWEEN 0 AND 1 "
            "AND x1 IS NOT NULL AND state IN ('tentative','tracked') AND visibility <> 'lost') OR "
            "(source = 'predicted' AND detection_index IS NULL AND detection_confidence IS NULL "
            "AND x1 IS NOT NULL AND state <> 'removed' AND visibility <> 'visible') OR "
            "(source = 'unobserved' AND detection_index IS NULL AND detection_confidence IS NULL "
            "AND x1 IS NULL AND state IN ('lost','removed') AND visibility <> 'visible')",
            name="ck_tracking_observation_evidence",
        ),
        CheckConstraint(
            "(NOT is_transition AND previous_state IS NULL AND state <> 'removed') OR "
            "(is_transition AND ("
            "(previous_state IS NULL AND state IN ('tentative','tracked')) OR "
            "(previous_state IS NOT NULL AND ("
            "(previous_state = 'tentative' AND state IN ('tracked','removed')) OR "
            "(previous_state = 'tracked' AND state IN ('lost','removed')) OR "
            "(previous_state = 'lost' AND state IN ('tracked','removed'))))))",
            name="ck_tracking_transition",
        ),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    frame_id: Mapped[int] = mapped_column(BigInteger)
    run_id: Mapped[int] = mapped_column(BigInteger)
    detection_frame_id: Mapped[int] = mapped_column(BigInteger)
    tracker_id: Mapped[int] = mapped_column(BigInteger)
    class_id: Mapped[int] = mapped_column(Integer)
    class_name: Mapped[str] = mapped_column(String(150))
    state: Mapped[str] = mapped_column(String(20))
    source: Mapped[str] = mapped_column(String(20))
    visibility: Mapped[str] = mapped_column(String(20))
    detection_index: Mapped[int | None] = mapped_column(Integer)
    detection_confidence: Mapped[float | None] = mapped_column(Float)
    tracking_confidence: Mapped[float | None] = mapped_column(Float)
    x1: Mapped[float | None] = mapped_column(Float)
    y1: Mapped[float | None] = mapped_column(Float)
    x2: Mapped[float | None] = mapped_column(Float)
    y2: Mapped[float | None] = mapped_column(Float)
    is_transition: Mapped[bool] = mapped_column(Boolean)
    previous_state: Mapped[str | None] = mapped_column(String(20))
