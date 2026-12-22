"""Add researcher Track/Subject assignment approval journal.

Revision ID: 1030a1e00001
Revises: 1020a1e00001
"""
from alembic import op
import sqlalchemy as sa

revision = "1030a1e00001"
down_revision = "1020a1e00001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "track_assignment_decisions",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("track_id", sa.Integer(), sa.ForeignKey("tracks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("track_revision", sa.BigInteger(), nullable=False),
        sa.Column("previous_subject_id", sa.Integer(), nullable=True),
        sa.Column("new_subject_id", sa.Integer(), nullable=True),
        sa.Column("operation", sa.String(10), nullable=False),
        sa.Column("reviewer_id", sa.String(80), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("track_id", "track_revision", name="uq_track_assignment_revision"),
        sa.CheckConstraint("track_revision >= 2", name="ck_track_assignment_revision"),
        sa.CheckConstraint(
            "(previous_subject_id IS NULL OR previous_subject_id > 0) AND "
            "(new_subject_id IS NULL OR new_subject_id > 0)",
            name="ck_track_assignment_subject_ids",
        ),
        sa.CheckConstraint(
            "(operation = 'assign' AND previous_subject_id IS NULL AND new_subject_id IS NOT NULL) OR "
            "(operation = 'reassign' AND previous_subject_id IS NOT NULL AND new_subject_id IS NOT NULL "
            "AND previous_subject_id <> new_subject_id) OR "
            "(operation = 'detach' AND previous_subject_id IS NOT NULL AND new_subject_id IS NULL)",
            name="ck_track_assignment_transition",
        ),
        sa.CheckConstraint(
            "length(btrim(reviewer_id)) > 0 AND length(btrim(reason)) > 0",
            name="ck_track_assignment_approval_text",
        ),
    )

    op.create_index("ix_track_assignment_previous_subject", "track_assignment_decisions", ["previous_subject_id"])
    op.create_index("ix_track_assignment_new_subject", "track_assignment_decisions", ["new_subject_id"])


def downgrade() -> None:
    # Drops journal evidence only; current Track links are intentionally retained.
    op.drop_table("track_assignment_decisions")
