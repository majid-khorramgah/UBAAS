"""Add researcher-approved trajectory point edit journal."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "1150a1e00001"
down_revision = "1110a1e00001"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "trajectory_point_revisions",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("point_id", sa.BigInteger(), sa.ForeignKey("trajectory_points.id", ondelete="CASCADE"), nullable=False),
        sa.Column("point_revision", sa.BigInteger(), nullable=False),
        sa.Column("trajectory_revision", sa.BigInteger(), nullable=False),
        sa.Column("track_revision", sa.BigInteger(), nullable=False),
        sa.Column("operation", sa.String(10), nullable=False),
        sa.Column("before", JSONB(none_as_null=True)),
        sa.Column("after", JSONB(none_as_null=True), nullable=False),
        sa.Column("observation_id", sa.BigInteger(), sa.ForeignKey("tracking_observations.id",
            name="fk_trajectory_history_observation", deferrable=True, initially="DEFERRED")),
        sa.Column("box_revision_id", sa.BigInteger(), sa.ForeignKey("bounding_box_revisions.id",
            name="fk_trajectory_history_box", deferrable=True, initially="DEFERRED")),
        sa.Column("reviewer_id", sa.String(80), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("point_id", "point_revision", name="uq_trajectory_point_history"),
        sa.CheckConstraint("point_revision >= 1 AND trajectory_revision >= 1 AND track_revision >= 1",
                           name="ck_trajectory_history_revisions"),
        sa.CheckConstraint("operation IN ('create','move','delete','restore')", name="ck_trajectory_history_operation"),
        sa.CheckConstraint("(operation = 'create' AND before IS NULL AND point_revision = 1) OR "
                           "(operation <> 'create' AND before IS NOT NULL AND point_revision > 1)",
                           name="ck_trajectory_history_before"),
        sa.CheckConstraint("jsonb_typeof(after) = 'object' AND (before IS NULL OR jsonb_typeof(before) = 'object')",
                           name="ck_trajectory_history_snapshot"),
    )


def downgrade():
    op.execute("""DO $$ BEGIN
      LOCK TABLE trajectory_point_revisions IN ACCESS EXCLUSIVE MODE;
      IF EXISTS (SELECT 1 FROM trajectory_point_revisions) THEN
        RAISE EXCEPTION 'Trajectory point edit history prevents downgrade';
      END IF;
    END $$""")
    op.drop_table("trajectory_point_revisions")
