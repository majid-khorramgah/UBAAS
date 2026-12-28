"""Append-only desktop capture lifecycle changes after Phase 18.21.2."""
from datetime import datetime
from sqlalchemy import BigInteger,ForeignKey,String,DateTime,UniqueConstraint,func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped,mapped_column
from src.database.base import Base

class CaptureDecision(Base):
    __tablename__="desktop_capture_decisions"
    __table_args__=(UniqueConstraint("track_id","capture_revision",name="uq_capture_decision_version"),)
    id:Mapped[int]=mapped_column(BigInteger,primary_key=True)
    track_id:Mapped[int]=mapped_column(ForeignKey("tracks.id",ondelete="CASCADE"),index=True)
    capture_revision:Mapped[int]=mapped_column()
    operation:Mapped[str]=mapped_column(String(20))
    before:Mapped[dict]=mapped_column(JSONB)
    after:Mapped[dict]=mapped_column(JSONB)
    reviewer_id:Mapped[str]=mapped_column(String(80))
    reason:Mapped[str]=mapped_column(String(500))
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
