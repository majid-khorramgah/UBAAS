"""Audit receipt for explicitly deleting empty archived catalogue entries."""
from datetime import datetime
from sqlalchemy import BigInteger,String,DateTime,func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped,mapped_column
from src.database.base import Base

class CatalogueDeletion(Base):
    __tablename__="catalogue_deletions"
    id:Mapped[int]=mapped_column(BigInteger,primary_key=True)
    entity_kind:Mapped[str]=mapped_column(String(10))
    entity_id:Mapped[int]=mapped_column()
    project_id:Mapped[int]=mapped_column()
    reviewer_id:Mapped[str]=mapped_column(String(80))
    reason:Mapped[str]=mapped_column(String(500))
    snapshot:Mapped[dict|None]=mapped_column(JSONB(none_as_null=True))
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
