"""Append-only Track/Subject assignment compensation journal."""
from alembic import op
import sqlalchemy as sa

revision = "1072a1e00001"
down_revision = "1071a1e00001"
branch_labels = None
depends_on = None


def upgrade():
    op.create_unique_constraint("uq_assignment_track_decision", "track_assignment_decisions",
                                ["track_id", "id"])
    op.create_table(
        "track_assignment_revisions",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("track_id", sa.Integer(), nullable=False),
        sa.Column("track_revision", sa.BigInteger(), nullable=False),
        sa.Column("target_id", sa.BigInteger(), nullable=False),
        sa.Column("previous_subject_id", sa.Integer(), nullable=True),
        sa.Column("new_subject_id", sa.Integer(), nullable=True),
        sa.Column("operation", sa.String(4), nullable=False),
        sa.Column("reviewer_id", sa.String(80), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["track_id", "target_id"],
            ["track_assignment_decisions.track_id", "track_assignment_decisions.id"],
            name="fk_assignment_revision_target", ondelete="CASCADE",
        ),
        sa.UniqueConstraint("track_id", "track_revision", name="uq_assignment_compensation_revision"),
        sa.CheckConstraint("track_revision >= 2 AND operation IN ('undo', 'redo')",
                           name="ck_assignment_compensation_operation"),
        sa.CheckConstraint(
            "(previous_subject_id IS NULL OR previous_subject_id > 0) AND "
            "(new_subject_id IS NULL OR new_subject_id > 0) AND "
            "previous_subject_id IS DISTINCT FROM new_subject_id",
            name="ck_assignment_compensation_transition",
        ),
        sa.CheckConstraint("length(btrim(reviewer_id)) > 0 AND length(btrim(reason)) > 0",
                           name="ck_assignment_compensation_approval"),
    )
    op.create_index("ix_assignment_revision_target", "track_assignment_revisions", ["track_id", "target_id"])


def downgrade():
    # Removing a populated journal would make the original assignment history disagree
    # with the live link. Never silently discard compensating decisions.
    op.execute("""DO $$ BEGIN
        LOCK TABLE track_assignment_revisions IN ACCESS EXCLUSIVE MODE;
        IF EXISTS (SELECT 1 FROM track_assignment_revisions) THEN
            RAISE EXCEPTION 'Assignment compensation history prevents downgrade';
        END IF;
    END $$""")
    op.drop_table("track_assignment_revisions")
    op.drop_constraint("uq_assignment_track_decision", "track_assignment_decisions", type_="unique")
