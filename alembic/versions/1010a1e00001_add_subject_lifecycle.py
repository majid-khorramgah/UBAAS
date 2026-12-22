"""Add researcher-controlled subject lifecycle without deleting legacy data.

Revision ID: 1010a1e00001
Revises: 98c0a1e00001
"""
from alembic import op
import sqlalchemy as sa

revision = "1010a1e00001"
down_revision = "98c0a1e00001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Constant server defaults preserve the existing subjects as active v1.
    op.add_column("subjects", sa.Column("is_active", sa.Boolean(),
                                        server_default=sa.text("true"), nullable=False))
    op.add_column("subjects", sa.Column("revision", sa.BigInteger(),
                                        server_default=sa.text("1"), nullable=False))
    op.add_column("subjects", sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("subjects", sa.Column("archive_reason", sa.String(500), nullable=True))
    op.create_check_constraint("ck_subject_revision_positive", "subjects", "revision >= 1")
    op.create_check_constraint(
        "ck_subject_archive_state", "subjects",
        "(is_active AND archived_at IS NULL AND archive_reason IS NULL) OR "
        "(NOT is_active AND archived_at IS NOT NULL AND archive_reason IS NOT NULL "
        "AND length(btrim(archive_reason)) > 0)",
    )


def downgrade() -> None:
    # Downgrading removes lifecycle state, revisions and archive metadata.
    # It does not delete subjects or alter their existing relationship keys.
    op.drop_constraint("ck_subject_archive_state", "subjects", type_="check")
    op.drop_constraint("ck_subject_revision_positive", "subjects", type_="check")
    for name in ("archive_reason", "archived_at", "revision", "is_active"):
        op.drop_column("subjects", name)
