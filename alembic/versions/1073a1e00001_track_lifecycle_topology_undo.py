"""Lifecycle and topology compensation journals."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "1073a1e00001"
down_revision = "1072a1e00001"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("track_lifecycle_revisions",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("track_id", sa.Integer(), sa.ForeignKey("tracks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("track_revision", sa.BigInteger(), nullable=False),
        sa.Column("operation", sa.String(10), nullable=False),
        sa.Column("target_id", sa.BigInteger(), sa.ForeignKey("track_lifecycle_revisions.id", ondelete="CASCADE")),
        sa.Column("before", JSONB(none_as_null=True)),
        sa.Column("after", JSONB(), nullable=False),
        sa.Column("reviewer_id", sa.String(80)),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("track_id", "track_revision", name="uq_lifecycle_revision"),
        sa.CheckConstraint("track_revision >= 1 AND operation IN ('create','update','archive','restore','undo','redo')", name="ck_lifecycle_operation"),
        sa.CheckConstraint("(operation IN ('undo','redo')) = (target_id IS NOT NULL)", name="ck_lifecycle_target"),
        sa.CheckConstraint("length(btrim(reason)) > 0", name="ck_lifecycle_reason"))
    op.create_table("track_topology_revisions",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("target_id", sa.BigInteger(), sa.ForeignKey("track_edit_operations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("operation", sa.String(4), nullable=False),
        sa.Column("before_revisions", JSONB(), nullable=False),
        sa.Column("after_revisions", JSONB(), nullable=False),
        sa.Column("reviewer_id", sa.String(80), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("operation IN ('undo','redo') AND length(btrim(reviewer_id)) > 0 AND length(btrim(reason)) > 0", name="ck_topology_compensation"))
    op.create_index("ix_track_topology_revisions_target_id", "track_topology_revisions", ["target_id"])


def downgrade():
    op.execute("""DO $$ BEGIN
        LOCK TABLE track_lifecycle_revisions, track_topology_revisions IN ACCESS EXCLUSIVE MODE;
        IF EXISTS (SELECT 1 FROM track_lifecycle_revisions) OR EXISTS (SELECT 1 FROM track_topology_revisions) THEN
            RAISE EXCEPTION 'Track revision history prevents downgrade';
        END IF;
    END $$""")
    op.drop_table("track_topology_revisions")
    op.drop_table("track_lifecycle_revisions")
