"""Persistent membership of a multi-subject behavioural event."""
from sqlalchemy import ForeignKeyConstraint, Index
from sqlalchemy.orm import Mapped, mapped_column

from src.database.base import Base


class EventSubject(Base):
    __tablename__ = "event_subjects"
    __table_args__ = (
        ForeignKeyConstraint(
            ["event_id", "project_id"],
            ["behavioural_events.id", "behavioural_events.project_id"],
            ondelete="CASCADE", name="fk_event_subject_event_project",
        ),
        ForeignKeyConstraint(
            ["subject_id", "project_id"],
            ["subjects.id", "subjects.project_id"],
            ondelete="NO ACTION", deferrable=True, initially="DEFERRED",
            name="fk_event_subject_subject_project",
        ),
        Index("ix_event_subjects_subject_id", "subject_id"),
    )
    event_id: Mapped[int] = mapped_column(primary_key=True)
    subject_id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(nullable=False)
