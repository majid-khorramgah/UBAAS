"""Definition edit history for the Phase 18.21.1 desktop workflows."""
from datetime import datetime
from sqlalchemy import BigInteger,ForeignKey,String,DateTime,UniqueConstraint,func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped,mapped_column
from src.database.base import Base

class EthogramDefinitionRevision(Base):
    __tablename__="ethogram_definition_revisions"
    __table_args__=(UniqueConstraint("category_id","definition_version",name="uq_ethogram_history_version"),)
    id:Mapped[int]=mapped_column(BigInteger,primary_key=True)
    category_id:Mapped[int]=mapped_column(ForeignKey("behaviour_categories.id",ondelete="CASCADE"),index=True)
    definition_version:Mapped[int]=mapped_column(nullable=False)
    before:Mapped[dict|None]=mapped_column(JSONB(none_as_null=True))
    after:Mapped[dict]=mapped_column(JSONB)
    reviewer_id:Mapped[str]=mapped_column(String(80))
    reason:Mapped[str]=mapped_column(String(500))
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),server_default=func.now())
