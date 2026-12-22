"""Add research trajectories and trajectory points."""
from alembic import op
import sqlalchemy as sa

revision = "1110a1e00001"
down_revision = "1073a1e00001"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "trajectories",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("track_id", sa.Integer(), sa.ForeignKey("tracks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("coordinate_system", sa.String(20), nullable=False, server_default="image_pixel"),
        sa.Column("revision", sa.BigInteger(), nullable=False, server_default=sa.text("1")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("track_id", name="uq_trajectory_track"),
        sa.CheckConstraint("coordinate_system = 'image_pixel'", name="ck_trajectory_coordinate_system"),
        sa.CheckConstraint("revision >= 1", name="ck_trajectory_revision"),
    )
    op.create_table(
        "trajectory_points",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("trajectory_id", sa.BigInteger(), sa.ForeignKey("trajectories.id", ondelete="CASCADE"), nullable=False),
        sa.Column("frame_number", sa.BigInteger(), nullable=False),
        sa.Column("timestamp", sa.Float(), nullable=False),
        sa.Column("x", sa.Float(), nullable=False),
        sa.Column("y", sa.Float(), nullable=False),
        sa.Column("source", sa.String(24), nullable=False),
        sa.Column("observation_id", sa.BigInteger(), sa.ForeignKey(
            "tracking_observations.id", name="fk_trajectory_point_observation", deferrable=True, initially="DEFERRED")),
        sa.Column("box_revision_id", sa.BigInteger(), sa.ForeignKey(
            "bounding_box_revisions.id", name="fk_trajectory_point_box_revision", deferrable=True, initially="DEFERRED")),
        sa.Column("confidence", sa.Float()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("revision", sa.BigInteger(), nullable=False, server_default=sa.text("1")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("trajectory_id", "frame_number", name="uq_trajectory_point_frame"),
        sa.CheckConstraint("frame_number >= 0 AND revision >= 1", name="ck_trajectory_point_frame_revision"),
        sa.CheckConstraint(
            "timestamp >= 0 AND timestamp < 'Infinity'::float8 AND "
            "x >= 0 AND x < 'Infinity'::float8 AND y >= 0 AND y < 'Infinity'::float8",
            name="ck_trajectory_point_geometry"),
        sa.CheckConstraint("confidence IS NULL OR confidence BETWEEN 0 AND 1", name="ck_trajectory_point_confidence"),
        sa.CheckConstraint(
            "(source = 'manual' AND observation_id IS NULL AND box_revision_id IS NULL AND confidence IS NULL) OR "
            "(source = 'tracking_observation' AND observation_id IS NOT NULL AND box_revision_id IS NULL) OR "
            "(source = 'research_box' AND observation_id IS NULL AND box_revision_id IS NOT NULL AND confidence IS NULL)",
            name="ck_trajectory_point_source"),
    )
    op.create_index("ix_trajectory_points_observation_id", "trajectory_points", ["observation_id"])
    op.create_index("ix_trajectory_points_box_revision_id", "trajectory_points", ["box_revision_id"])


def downgrade():
    op.execute("""DO $$ BEGIN
        LOCK TABLE trajectories, trajectory_points IN ACCESS EXCLUSIVE MODE;
        IF EXISTS (SELECT 1 FROM trajectories) OR EXISTS (SELECT 1 FROM trajectory_points) THEN
            RAISE EXCEPTION 'Research trajectory data prevents downgrade';
        END IF;
    END $$""")
    op.drop_table("trajectory_points")
    op.drop_table("trajectories")
