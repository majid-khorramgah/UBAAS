
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    String,
    Text,
    Integer,
    BigInteger,
    Float,
    Boolean,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    FetchedValue,
    CheckConstraint,
    UniqueConstraint,
    Index,
    text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database.base import Base


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class Project(Base, TimestampMixin):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)

    name: Mapped[str] = mapped_column(
        String(200), nullable=False
    )

    description: Mapped[Optional[str]] = mapped_column(Text)

    city: Mapped[Optional[str]] = mapped_column(String(100))
    country: Mapped[Optional[str]] = mapped_column(String(100))

    catalogue_revision: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("1"))
    archived_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    videos: Mapped[list["Video"]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
    )

    subjects: Mapped[list["Subject"]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
    )

    behaviour_categories: Mapped[list["BehaviourCategory"]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
    )


class Video(Base, TimestampMixin):
    __tablename__ = "videos"

    __table_args__ = (
        UniqueConstraint("id", "project_id", name="uq_video_id_project"),
        CheckConstraint(
            "duration IS NULL OR duration >= 0",
            name="ck_video_duration",
        ),
        CheckConstraint(
            "width IS NULL OR width > 0",
            name="ck_video_width",
        ),
        CheckConstraint(
            "height IS NULL OR height > 0",
            name="ck_video_height",
        ),
        CheckConstraint(
            "fps IS NULL OR fps > 0",
            name="ck_video_fps",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    filename: Mapped[str] = mapped_column(
        String(255), nullable=False
    )

    file_path: Mapped[str] = mapped_column(
        String(1000), nullable=False
    )

    duration: Mapped[Optional[float]] = mapped_column(Float)
    width: Mapped[Optional[int]] = mapped_column(Integer)
    height: Mapped[Optional[int]] = mapped_column(Integer)
    fps: Mapped[Optional[float]] = mapped_column(Float)

    description: Mapped[Optional[str]] = mapped_column(Text)

    codec: Mapped[Optional[str]] = mapped_column(String(100))
    file_size: Mapped[Optional[int]] = mapped_column(Integer)

    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    catalogue_revision: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default=text("1"))
    archived_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    content_sha256: Mapped[Optional[str]] = mapped_column(String(64))

    project: Mapped["Project"] = relationship(
        back_populates="videos"
    )

    segments: Mapped[list["SpatialSegment"]] = relationship(
        back_populates="video",
        cascade="all, delete-orphan",
    )

    tracks: Mapped[list["Track"]] = relationship(
        back_populates="video",
        cascade="all, delete-orphan",
    )

    detection_runs: Mapped[list["DetectionRun"]] = relationship(
        back_populates="video",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class SpatialSegment(Base, TimestampMixin):
    __tablename__ = "spatial_segments"

    __table_args__ = (
        UniqueConstraint("id", "video_id", name="uq_segment_id_video"),
        CheckConstraint(
            "start_time >= 0 AND end_time > start_time",
            name="ck_segment_time_range",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    video_id: Mapped[int] = mapped_column(
        ForeignKey("videos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    location_name: Mapped[str] = mapped_column(
        String(200), nullable=False
    )

    city: Mapped[Optional[str]] = mapped_column(String(100))
    country: Mapped[Optional[str]] = mapped_column(String(100))

    start_time: Mapped[float] = mapped_column(
        Float, nullable=False
    )

    end_time: Mapped[float] = mapped_column(
        Float, nullable=False
    )

    description: Mapped[Optional[str]] = mapped_column(Text)
    notes: Mapped[Optional[str]] = mapped_column(Text)

    video: Mapped["Video"] = relationship(
        back_populates="segments"
    )


class Subject(Base, TimestampMixin):
    __tablename__ = "subjects"

    __table_args__ = (
        UniqueConstraint("id", "project_id", name="uq_subject_id_project"),
        UniqueConstraint(
            "project_id",
            "subject_code",
            name="uq_subject_project_code",
        ),
        CheckConstraint(
            "revision >= 1", name="ck_subject_revision_positive",
        ),
        CheckConstraint(
            "(is_active AND archived_at IS NULL AND archive_reason IS NULL) OR "
            "(NOT is_active AND archived_at IS NOT NULL AND archive_reason IS NOT NULL "
            "AND length(btrim(archive_reason)) > 0)",
            name="ck_subject_archive_state",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    subject_code: Mapped[str] = mapped_column(
        String(50), nullable=False
    )

    notes: Mapped[Optional[str]] = mapped_column(Text)

    research_attributes: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"), nullable=False)

    is_active: Mapped[bool] = mapped_column(
        Boolean, server_default=text("true"), nullable=False,
    )
    revision: Mapped[int] = mapped_column(
        BigInteger, server_default=text("1"), nullable=False,
    )
    archived_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    archive_reason: Mapped[Optional[str]] = mapped_column(String(500))

    project: Mapped["Project"] = relationship(
        back_populates="subjects"
    )

    tracks: Mapped[list["Track"]] = relationship(
        back_populates="subject",
    )


class Track(Base, TimestampMixin):
    __tablename__ = "tracks"

    __table_args__ = (
        UniqueConstraint(
            "video_id",
            "track_code",
            name="uq_track_video_code",
        ),
        CheckConstraint(
            "start_time >= 0 AND end_time >= start_time",
            name="ck_track_time_range",
        ),
        CheckConstraint("revision >= 1", name="ck_track_revision_positive"),
        CheckConstraint(
            "(is_active AND archived_at IS NULL AND archive_reason IS NULL) OR "
            "(NOT is_active AND archived_at IS NOT NULL AND archive_reason IS NOT NULL "
            "AND length(btrim(archive_reason)) > 0)",
            name="ck_track_archive_state",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    video_id: Mapped[int] = mapped_column(
        ForeignKey("videos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    subject_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("subjects.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    track_code: Mapped[str] = mapped_column(
        String(50), nullable=False
    )

    start_time: Mapped[float] = mapped_column(
        Float, nullable=False
    )

    end_time: Mapped[float] = mapped_column(
        Float, nullable=False
    )

    tracker_name: Mapped[Optional[str]] = mapped_column(
        String(100)
    )

    is_manual: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean, server_default=text("true"), nullable=False,
    )
    revision: Mapped[int] = mapped_column(
        BigInteger, server_default=text("1"), nullable=False,
    )
    archived_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    archive_reason: Mapped[Optional[str]] = mapped_column(String(500))

    video: Mapped["Video"] = relationship(
        back_populates="tracks"
    )

    subject: Mapped[Optional["Subject"]] = relationship(
        back_populates="tracks"
    )


class BehaviourCategory(Base, TimestampMixin):
    __tablename__ = "behaviour_categories"

    __table_args__ = (
        CheckConstraint("""operational_profile IS NULL OR (
    exclusive_group IS NULL AND (
        (operational_profile = 'SOCIAL_V1' AND code = 'SOCIAL' AND dimension = 'SOCIAL_INTERACTION')
        OR (operational_profile = 'GROUP_V1' AND code = 'GROUP' AND dimension = 'GROUP_MEMBERSHIP')
    )
)""", name="ck_category_operational_profile"),
        UniqueConstraint(
            "project_id",
            "code",
            name="uq_behaviour_project_code",
        ),
        ForeignKeyConstraint(["project_id","parent_code"],["behaviour_categories.project_id","behaviour_categories.code"],name="fk_behaviour_parent_code"),
        CheckConstraint("event_kind IN ('any','point','state')",name="ck_behaviour_event_kind"),
        CheckConstraint("parent_code IS NULL OR parent_code <> code",name="ck_behaviour_not_own_parent"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    code: Mapped[str] = mapped_column(
        String(50), nullable=False
    )

    name: Mapped[str] = mapped_column(
        String(150), nullable=False
    )

    definition: Mapped[Optional[str]] = mapped_column(Text)

    color: Mapped[str] = mapped_column(
        String(20), default="#3498DB", nullable=False
    )

    shortcut: Mapped[Optional[str]] = mapped_column(
        String(30)
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )

    dimension: Mapped[str] = mapped_column(String(50), server_default="UNCLASSIFIED", nullable=False)
    exclusive_group: Mapped[Optional[str]] = mapped_column(String(50))
    definition_version: Mapped[int] = mapped_column(Integer, server_default="1", nullable=False)
    operational_profile: Mapped[Optional[str]] = mapped_column(String(50))
    parent_code: Mapped[Optional[str]] = mapped_column(String(50))
    event_kind: Mapped[str] = mapped_column(String(10),server_default="any",nullable=False)
    alternate_shortcuts: Mapped[list] = mapped_column(JSONB,server_default=text("'[]'::jsonb"),nullable=False)
    custom_fields: Mapped[dict] = mapped_column(JSONB,server_default=text("'{}'::jsonb"),nullable=False)


    project: Mapped["Project"] = relationship(
        back_populates="behaviour_categories"
    )


class BehaviouralEvent(Base, TimestampMixin):
    __tablename__ = "behavioural_events"

    __table_args__ = (
        CheckConstraint("revision >= 0", name="ck_event_revision_nonnegative"),
        UniqueConstraint("id", "project_id", name="uq_event_id_project"),
        ForeignKeyConstraint(["segment_id", "video_id"], ["spatial_segments.id", "spatial_segments.video_id"],
                             ondelete="NO ACTION", deferrable=True, initially="DEFERRED",
                             name="fk_event_segment_video"),
        CheckConstraint("""(
    (ethogram_snapshot->>'operational_profile') IS NULL
    AND (ethogram_snapshot->'operational_evidence') IS NULL
) OR (
    is_multi_subject
    AND COALESCE(
        ((ethogram_snapshot->>'operational_profile') = 'SOCIAL_V1'
         AND (ethogram_snapshot->>'code') = 'SOCIAL'
         AND (ethogram_snapshot->>'dimension') = 'SOCIAL_INTERACTION')
        OR ((ethogram_snapshot->>'operational_profile') = 'GROUP_V1'
         AND (ethogram_snapshot->>'code') = 'GROUP'
         AND (ethogram_snapshot->>'dimension') = 'GROUP_MEMBERSHIP'
         AND end_time > start_time), false)
    AND ((ethogram_snapshot->'operational_evidence'->>'profile')
         = (ethogram_snapshot->>'operational_profile')) IS TRUE
    AND (jsonb_typeof(ethogram_snapshot->'operational_evidence') = 'object') IS TRUE
    AND (CASE WHEN jsonb_typeof(ethogram_snapshot->'operational_evidence'->'cues') = 'array'
              THEN jsonb_array_length(ethogram_snapshot->'operational_evidence'->'cues') > 0
              ELSE false END)
    AND (jsonb_typeof(ethogram_snapshot->'operational_evidence'->'observation') = 'string'
         AND length(btrim(ethogram_snapshot->'operational_evidence'->>'observation')) BETWEEN 1 AND 2000) IS TRUE
)""", name="ck_event_operational_snapshot"),
        CheckConstraint(
            "NOT is_multi_subject OR (subject_id IS NULL AND track_id IS NULL)",
            name="ck_event_multi_subject_no_primary",
        ),
        CheckConstraint(
            "start_time >= 0 AND end_time >= start_time",
            name="ck_event_time_range",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    video_id: Mapped[int] = mapped_column(
        ForeignKey("videos.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    segment_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)

    # Captured by the association trigger; NULL for old links whose history is unknown.
    segment_snapshot: Mapped[Optional[dict]] = mapped_column(
        JSONB(none_as_null=True), server_default=FetchedValue(), server_onupdate=FetchedValue(),
    )

    subject_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("subjects.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    track_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("tracks.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    is_multi_subject: Mapped[bool] = mapped_column(
        Boolean, server_default=text("false"), nullable=False,
    )

    # Null means the historical definition was not captured (legacy event).
    ethogram_snapshot: Mapped[Optional[dict]] = mapped_column(JSONB(none_as_null=True))

    behaviour_category_id: Mapped[int] = mapped_column(
        ForeignKey("behaviour_categories.id"),
        nullable=False,
        index=True,
    )

    start_time: Mapped[float] = mapped_column(
        Float, nullable=False
    )

    end_time: Mapped[float] = mapped_column(
        Float, nullable=False
    )

    confidence: Mapped[Optional[float]] = mapped_column(Float)

    validation_status: Mapped[str] = mapped_column(
        String(30),
        default="pending",
        nullable=False,
    )

    notes: Mapped[Optional[str]] = mapped_column(Text)
    # Zero identifies pre-contract/legacy events; managed histories start at one.
    revision: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))



class DetectionRun(Base, TimestampMixin):
    """One independent detector execution on one video, with provenance."""

    __tablename__ = "detection_runs"
    __table_args__ = (
        CheckConstraint("length(trim(model_name)) > 0", name="ck_detection_run_model_name"),
        CheckConstraint("length(trim(model_version)) > 0", name="ck_detection_run_model_version"),
        CheckConstraint("length(trim(backend)) > 0", name="ck_detection_run_backend"),
        CheckConstraint("weights_sha256 IS NULL OR weights_sha256 ~ '^[0-9a-f]{64}$'",
                        name="ck_detection_run_weights_hash"),
        CheckConstraint("source_sha256 IS NULL OR source_sha256 ~ '^[0-9a-f]{64}$'",
                        name="ck_detection_run_source_hash"),
        CheckConstraint("jsonb_typeof(configuration) = 'object'", name="ck_detection_run_configuration"),
        CheckConstraint("jsonb_typeof(environment) = 'object'", name="ck_detection_run_environment"),
        CheckConstraint("timestamp_basis IN ('nominal_fps', 'pts', 'provided')",
                        name="ck_detection_run_timestamp_basis"),
        CheckConstraint("status IN ('pending', 'running', 'completed', 'failed', 'cancelled')",
                        name="ck_detection_run_status"),
        CheckConstraint("finished_at IS NULL OR (started_at IS NOT NULL AND finished_at >= started_at)",
                        name="ck_detection_run_time_order"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"), index=True)
    backend: Mapped[str] = mapped_column(String(100))
    model_name: Mapped[str] = mapped_column(String(255))
    model_version: Mapped[str] = mapped_column(String(255))
    weights_sha256: Mapped[str | None] = mapped_column(String(64))
    source_sha256: Mapped[str | None] = mapped_column(String(64))
    configuration: Mapped[dict] = mapped_column(JSONB)
    environment: Mapped[dict] = mapped_column(JSONB)
    timestamp_basis: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(20), server_default=text("'pending'"))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    video: Mapped["Video"] = relationship(back_populates="detection_runs")
    frames: Mapped[list["DetectionFrame"]] = relationship(
        back_populates="run", cascade="all, delete-orphan", passive_deletes=True,
        order_by="DetectionFrame.frame_index",
    )


class DetectionFrame(Base):
    """A successfully processed frame, including frames with zero detections."""

    __tablename__ = "detection_frames"
    __table_args__ = (
        UniqueConstraint("run_id", "frame_index", name="uq_detection_frame_run_index"),
        UniqueConstraint("id", "run_id", name="uq_detection_frame_id_run"),
        Index("ix_detection_frames_run_timestamp", "run_id", "timestamp_seconds"),
        CheckConstraint("frame_index >= 0", name="ck_detection_frame_index"),
        CheckConstraint("timestamp_seconds >= 0 AND timestamp_seconds < 'Infinity'::double precision",
                        name="ck_detection_frame_timestamp"),
        CheckConstraint("frame_width > 0 AND frame_height > 0", name="ck_detection_frame_dimensions"),
        CheckConstraint("processing_time_ms >= 0 AND processing_time_ms < 'Infinity'::double precision",
                        name="ck_detection_frame_processing_time"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    run_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("detection_runs.id", ondelete="CASCADE"))
    frame_index: Mapped[int] = mapped_column(BigInteger)
    timestamp_seconds: Mapped[float] = mapped_column(Float)
    frame_width: Mapped[int] = mapped_column(Integer)
    frame_height: Mapped[int] = mapped_column(Integer)
    processing_time_ms: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    run: Mapped["DetectionRun"] = relationship(back_populates="frames")
    detections: Mapped[list["DetectionRecord"]] = relationship(
        back_populates="frame", cascade="all, delete-orphan", passive_deletes=True,
        order_by="DetectionRecord.detection_index",
    )


class DetectionRecord(Base):
    """A raw detector proposal in a frame; never a Track or Subject identity."""

    __tablename__ = "detections"
    __table_args__ = (
        UniqueConstraint("frame_id", "detection_index", name="uq_detection_frame_ordinal"),
        CheckConstraint("detection_index >= 0", name="ck_detection_ordinal"),
        CheckConstraint("class_id >= 0", name="ck_detection_class_id"),
        CheckConstraint("length(trim(class_name)) > 0", name="ck_detection_class_name"),
        CheckConstraint("confidence >= 0 AND confidence <= 1", name="ck_detection_confidence"),
        CheckConstraint("x1 >= 0 AND y1 >= 0 AND x2 > x1 AND y2 > y1 "
                        "AND x2 < 'Infinity'::double precision AND y2 < 'Infinity'::double precision",
                        name="ck_detection_bbox_geometry"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    frame_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("detection_frames.id", ondelete="CASCADE"))
    detection_index: Mapped[int] = mapped_column(Integer)
    class_id: Mapped[int] = mapped_column(Integer)
    class_name: Mapped[str] = mapped_column(String(150))
    confidence: Mapped[float] = mapped_column(Float)
    x1: Mapped[float] = mapped_column(Float)
    y1: Mapped[float] = mapped_column(Float)
    x2: Mapped[float] = mapped_column(Float)
    y2: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    frame: Mapped["DetectionFrame"] = relationship(back_populates="detections")


from src.database.tracking_models import (  # noqa: E402,F401
    TrackingRun, TrackingFrame, TrackingProposal, TrackingObservationRecord,
)

from src.database.reid_models import (  # noqa: E402,F401
    ReIDReviewBatch, ReIDReviewCandidate, ReIDReviewEvent,
)

from src.database.track_assignment_models import TrackAssignmentDecision  # noqa: E402,F401

from src.database.track_edit_models import TrackEditOperation, TrackEditEventMove  # noqa: E402,F401

from src.database.bounding_box_models import ResearchBoundingBox, BoundingBoxRevision  # noqa: E402,F401

from src.database.track_state_models import ResearchTrackState  # noqa: E402,F401

from src.database.track_assignment_models import TrackAssignmentRevision  # noqa: E402,F401

from src.database.track_revision_models import TrackLifecycleRevision, TrackTopologyRevision  # noqa: E402,F401

from src.database.trajectory_models import Trajectory, TrajectoryPoint  # noqa: E402,F401

from src.database.trajectory_models import TrajectoryPointRevision  # noqa: E402,F401

from src.database.event_subject_models import EventSubject  # noqa: E402,F401

from src.database.behaviour_revision_models import BehaviourEventRevision

# Explicit desktop capture metadata registered in Base.metadata.
from src.database.desktop_capture_models import DesktopTrackCapture

from src.database.subject_video_models import SubjectVideoMembership  # noqa: E402,F401

from src.database.ethogram_history_models import EthogramDefinitionRevision  # noqa: E402,F401

from src.database.catalogue_deletion_models import CatalogueDeletion  # noqa: E402,F401

from src.database.duration_draft_models import DesktopDurationDraft  # noqa: E402,F401

from src.database.capture_history_models import CaptureDecision  # noqa: E402,F401

from src.database.subject_workspace_models import SubjectWorkspaceDecision  # noqa: E402,F401
