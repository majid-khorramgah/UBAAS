"""Append-only researcher annotation decision history."""
from datetime import datetime
from sqlalchemy import (Integer, String, Text, DateTime, ForeignKey, CheckConstraint, func)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column
from src.database.base import Base


class BehaviourEventRevision(Base):
    __tablename__ = "behaviour_event_revisions"
    __table_args__ = (
        CheckConstraint("revision > 0", name="ck_behaviour_revision_positive"),
        CheckConstraint("action IN ('submit','adopt','approve','reject','correct','restore')",
                        name="ck_behaviour_revision_action"),
        CheckConstraint("length(btrim(actor)) > 0 AND length(btrim(reason)) > 0",
                        name="ck_behaviour_revision_metadata"),
        CheckConstraint("jsonb_typeof(after_state) = 'object' AND "
                        "(before_state IS NULL OR jsonb_typeof(before_state) = 'object')",
                        name="ck_behaviour_revision_state"),
        CheckConstraint("(action = 'restore' AND source_revision IS NOT NULL AND source_revision > 0 AND source_revision < revision) "
                        "OR (action <> 'restore' AND source_revision IS NULL)",
                        name="ck_behaviour_revision_source"),
    )

    event_id: Mapped[int] = mapped_column(ForeignKey("behavioural_events.id", ondelete="RESTRICT"), primary_key=True)
    revision: Mapped[int] = mapped_column(Integer, primary_key=True)
    action: Mapped[str] = mapped_column(String(20), nullable=False)
    actor: Mapped[str] = mapped_column(String(200), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    before_state: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    after_state: Mapped[dict] = mapped_column(JSONB(none_as_null=True), nullable=False)
    source_revision: Mapped[int | None] = mapped_column(Integer)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
