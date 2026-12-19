
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    String,
    Text,
    Integer,
    Float,
    Boolean,
    DateTime,
    ForeignKey,
    CheckConstraint,
    UniqueConstraint,
    func,
)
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

    codec: Mapped[Optional[str]] = mapped_column(String(100))
    file_size: Mapped[Optional[int]] = mapped_column(Integer)

    imported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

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


class SpatialSegment(Base, TimestampMixin):
    __tablename__ = "spatial_segments"

    __table_args__ = (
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
        UniqueConstraint(
            "project_id",
            "subject_code",
            name="uq_subject_project_code",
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

    video: Mapped["Video"] = relationship(
        back_populates="tracks"
    )

    subject: Mapped[Optional["Subject"]] = relationship(
        back_populates="tracks"
    )


class BehaviourCategory(Base, TimestampMixin):
    __tablename__ = "behaviour_categories"

    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "code",
            name="uq_behaviour_project_code",
        ),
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

    project: Mapped["Project"] = relationship(
        back_populates="behaviour_categories"
    )


class BehaviouralEvent(Base, TimestampMixin):
    __tablename__ = "behavioural_events"

    __table_args__ = (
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

    segment_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("spatial_segments.id", ondelete="SET NULL"),
        nullable=True,
    )

    subject_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("subjects.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    track_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("tracks.id", ondelete="SET NULL"),
        nullable=True,
    )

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
