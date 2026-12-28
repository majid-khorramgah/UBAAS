"""Unreviewed desktop draft storage (distinct from behavioural events)."""
from datetime import datetime
from sqlalchemy import String,Integer,DateTime,ForeignKeyConstraint,Index,func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped,mapped_column
from src.database.base import Base

class DesktopDurationDraft(Base):
    __tablename__="desktop_duration_drafts"
    __table_args__=(
        ForeignKeyConstraint(["video_id","project_id"],["videos.id","videos.project_id"],name="fk_duration_draft_video_project",ondelete="CASCADE"),
        Index("ix_duration_draft_scope_actor","project_id","video_id","actor"),
    )
    draft_id:Mapped[str]=mapped_column(String(64),primary_key=True)
    project_id:Mapped[int]=mapped_column(Integer)
    video_id:Mapped[int]=mapped_column(Integer)
    actor:Mapped[str]=mapped_column(String(80))
    payload:Mapped[dict]=mapped_column(JSONB)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
