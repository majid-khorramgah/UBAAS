"""Add approved research Track split/merge and event move provenance.

Revision ID: 1040a1e00001
Revises: 1030a1e00001
"""
from alembic import op
import sqlalchemy as sa

revision = "1040a1e00001"
down_revision = "1030a1e00001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "track_edit_operations",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("video_id", sa.Integer(), sa.ForeignKey("videos.id", ondelete="CASCADE"), nullable=False),
        sa.Column("operation", sa.String(10), nullable=False),
        sa.Column("source_first_id", sa.Integer(), sa.ForeignKey("tracks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_second_id", sa.Integer(), sa.ForeignKey("tracks.id", ondelete="CASCADE"), nullable=True),
        sa.Column("source_first_revision", sa.BigInteger(), nullable=False),
        sa.Column("source_second_revision", sa.BigInteger(), nullable=True),
        sa.Column("result_first_id", sa.Integer(), sa.ForeignKey("tracks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("result_second_id", sa.Integer(), sa.ForeignKey("tracks.id", ondelete="CASCADE"), nullable=True),
        sa.Column("result_first_code", sa.String(50), nullable=False),
        sa.Column("result_second_code", sa.String(50), nullable=True),
        sa.Column("subject_id", sa.Integer(), nullable=True),
        sa.Column("start_time", sa.Float(), nullable=False),
        sa.Column("end_time", sa.Float(), nullable=False),
        sa.Column("split_time", sa.Float(), nullable=True),
        sa.Column("merge_gap", sa.Float(), nullable=True),
        sa.Column("max_gap_seconds", sa.Float(), nullable=True),
        sa.Column("moved_event_count", sa.Integer(), nullable=False),
        sa.Column("reviewer_id", sa.String(80), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "(operation = 'split' AND source_second_id IS NULL AND source_second_revision IS NULL "
            "AND result_second_id IS NOT NULL AND result_second_code IS NOT NULL "
            "AND split_time IS NOT NULL AND split_time > start_time AND split_time < end_time "
            "AND merge_gap IS NULL AND max_gap_seconds IS NULL) OR "
            "(operation = 'merge' AND source_second_id IS NOT NULL AND source_second_revision IS NOT NULL "
            "AND result_second_id IS NULL AND result_second_code IS NULL AND split_time IS NULL "
            "AND merge_gap IS NOT NULL AND max_gap_seconds IS NOT NULL "
            "AND merge_gap >= 0 AND max_gap_seconds >= merge_gap AND max_gap_seconds < 'Infinity'::float8)",
            name="ck_track_edit_shape",
        ),
        sa.CheckConstraint(
            "source_first_id <> result_first_id AND "
            "(source_second_id IS NULL OR (source_second_id <> source_first_id AND source_second_id <> result_first_id)) AND "
            "(result_second_id IS NULL OR (result_second_id <> source_first_id AND result_second_id <> result_first_id))",
            name="ck_track_edit_distinct_tracks",
        ),
        sa.CheckConstraint(
            "source_first_revision >= 2 AND (source_second_revision IS NULL OR source_second_revision >= 2) "
            "AND (subject_id IS NULL OR subject_id > 0) AND moved_event_count >= 0 AND moved_event_count <= 10000",
            name="ck_track_edit_counters",
        ),
        sa.CheckConstraint(
            "start_time >= 0 AND start_time < end_time AND end_time < 'Infinity'::float8",
            name="ck_track_edit_interval",
        ),
        sa.CheckConstraint(
            "length(btrim(reviewer_id)) > 0 AND length(btrim(reason)) > 0 "
            "AND length(btrim(result_first_code)) > 0 "
            "AND (result_second_code IS NULL OR length(btrim(result_second_code)) > 0)",
            name="ck_track_edit_text",
        ),
    )
    op.create_index("ix_track_edit_video_id", "track_edit_operations", ["video_id", "id"])
    for role in ("source_first", "source_second", "result_first", "result_second"):
        op.create_index(f"ix_track_edit_{role}", "track_edit_operations", [f"{role}_id"])
    op.create_table(
        "track_edit_event_moves",
        sa.Column("id", sa.BigInteger(), primary_key=True),
        sa.Column("operation_id", sa.BigInteger(), sa.ForeignKey("track_edit_operations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_id", sa.Integer(), nullable=False),
        sa.Column("previous_track_id", sa.Integer(), nullable=False),
        sa.Column("new_track_id", sa.Integer(), nullable=False),
        sa.UniqueConstraint("operation_id", "event_id", name="uq_track_edit_event_move"),
        sa.CheckConstraint(
            "event_id > 0 AND previous_track_id > 0 AND new_track_id > 0 AND previous_track_id <> new_track_id",
            name="ck_track_edit_event_move",
        ),
    )


def downgrade() -> None:
    # Dropping provenance cannot undo existing research edits or restore sources.
    op.drop_table("track_edit_event_moves")
    op.drop_table("track_edit_operations")
