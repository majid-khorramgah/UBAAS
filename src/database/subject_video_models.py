"""Explicit researcher identity membership, not evidence of presence."""
from sqlalchemy import ForeignKeyConstraint, String, DateTime, func
from sqlalchemy.orm import Mapped,mapped_column
from datetime import datetime
from src.database.base import Base

class SubjectVideoMembership(Base):
    __tablename__="subject_video_memberships"
    __table_args__=(
        ForeignKeyConstraint(["subject_id","project_id"],["subjects.id","subjects.project_id"],
                             name="fk_membership_subject_project",ondelete="CASCADE"),
        ForeignKeyConstraint(["video_id","project_id"],["videos.id","videos.project_id"],
                             name="fk_membership_video_project",ondelete="CASCADE"),
    )
    subject_id:Mapped[int]=mapped_column(primary_key=True)
    video_id:Mapped[int]=mapped_column(primary_key=True)
    project_id:Mapped[int]=mapped_column(nullable=False)
    reviewer_id:Mapped[str]=mapped_column(String(80),nullable=False)
    reason:Mapped[str]=mapped_column(String(500),nullable=False)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
