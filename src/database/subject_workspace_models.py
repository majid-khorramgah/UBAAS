"""Researcher-approved subject workspace decision journal."""
from datetime import datetime
from sqlalchemy import BigInteger,ForeignKey,String,DateTime,func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped,mapped_column
from src.database.base import Base
class SubjectWorkspaceDecision(Base):
    __tablename__="subject_workspace_decisions"
    id:Mapped[int]=mapped_column(BigInteger,primary_key=True)
    project_id:Mapped[int]=mapped_column(ForeignKey("projects.id",ondelete="CASCADE"),index=True)
    operation:Mapped[str]=mapped_column(String(20))
    payload:Mapped[dict]=mapped_column(JSONB)
    reviewer_id:Mapped[str]=mapped_column(String(80))
    reason:Mapped[str]=mapped_column(String(500))
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
