"""Add research Track lifecycle and event lookup index.

Revision ID: 1020a1e00001
Revises: 1010a1e00001
"""
from alembic import op
import sqlalchemy as sa

revision = "1020a1e00001"
down_revision = "1010a1e00001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tracks", sa.Column("is_active", sa.Boolean(),
                                      server_default=sa.text("true"), nullable=False))
    op.add_column("tracks", sa.Column("revision", sa.BigInteger(),
                                      server_default=sa.text("1"), nullable=False))
    op.add_column("tracks", sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("tracks", sa.Column("archive_reason", sa.String(500), nullable=True))
    op.create_check_constraint("ck_track_revision_positive", "tracks", "revision >= 1")
    op.create_check_constraint(
        "ck_track_archive_state", "tracks",
        "(is_active AND archived_at IS NULL AND archive_reason IS NULL) OR "
        "(NOT is_active AND archived_at IS NOT NULL AND archive_reason IS NOT NULL "
        "AND length(btrim(archive_reason)) > 0)",
    )
    op.create_index("ix_behavioural_events_track_id", "behavioural_events", ["track_id"])


def downgrade() -> None:
    # Downgrade discards lifecycle metadata but not historical Tracks/events.
    op.drop_index("ix_behavioural_events_track_id", table_name="behavioural_events")
    op.drop_constraint("ck_track_archive_state", "tracks", type_="check")
    op.drop_constraint("ck_track_revision_positive", "tracks", type_="check")
    for name in ("archive_reason", "archived_at", "revision", "is_active"):
        op.drop_column("tracks", name)
