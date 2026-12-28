"""Persist unsaved duration drafts separately from research events."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
revision="18212a1e0001"
down_revision="18211a1e0001"
branch_labels=None
depends_on=None

def upgrade():
    op.add_column("desktop_track_captures",sa.Column("capture_revision",sa.Integer(),server_default="1",nullable=False))
    op.create_table("desktop_capture_decisions",
        sa.Column("id",sa.BigInteger(),primary_key=True),
        sa.Column("track_id",sa.Integer(),sa.ForeignKey("tracks.id",ondelete="CASCADE"),nullable=False),
        sa.Column("capture_revision",sa.Integer(),nullable=False),
        sa.Column("operation",sa.String(20),nullable=False),
        sa.Column("before",JSONB(),nullable=False),
        sa.Column("after",JSONB(),nullable=False),
        sa.Column("reviewer_id",sa.String(80),nullable=False),
        sa.Column("reason",sa.String(500),nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.UniqueConstraint("track_id","capture_revision",name="uq_capture_decision_version"))
    op.create_index("ix_desktop_capture_decisions_track_id","desktop_capture_decisions",["track_id"])
    op.add_column("catalogue_deletions",sa.Column("snapshot",JSONB(none_as_null=True)))
    op.add_column("behaviour_categories",sa.Column("parent_code",sa.String(50)))
    op.add_column("behaviour_categories",sa.Column("event_kind",sa.String(10),server_default="any",nullable=False))
    op.add_column("behaviour_categories",sa.Column("alternate_shortcuts",JSONB(),server_default=sa.text("'[]'::jsonb"),nullable=False))
    op.add_column("behaviour_categories",sa.Column("custom_fields",JSONB(),server_default=sa.text("'{}'::jsonb"),nullable=False))
    op.create_foreign_key("fk_behaviour_parent_code","behaviour_categories","behaviour_categories",["project_id","parent_code"],["project_id","code"])
    op.create_check_constraint("ck_behaviour_event_kind","behaviour_categories","event_kind IN ('any','point','state')")
    op.create_check_constraint("ck_behaviour_not_own_parent","behaviour_categories","parent_code IS NULL OR parent_code <> code")
    op.create_table("desktop_duration_drafts",
        sa.Column("draft_id",sa.String(64),primary_key=True),
        sa.Column("project_id",sa.Integer(),nullable=False),
        sa.Column("video_id",sa.Integer(),nullable=False),
        sa.Column("actor",sa.String(80),nullable=False),
        sa.Column("payload",JSONB(),nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.ForeignKeyConstraint(["video_id","project_id"],["videos.id","videos.project_id"],name="fk_duration_draft_video_project",ondelete="CASCADE"))
    op.create_index("ix_duration_draft_scope_actor","desktop_duration_drafts",["project_id","video_id","actor"])

def downgrade():
    op.drop_table("desktop_duration_drafts")
    op.drop_table("desktop_capture_decisions")
    op.drop_column("desktop_track_captures","capture_revision")
    op.drop_column("catalogue_deletions","snapshot")
    op.drop_constraint("ck_behaviour_not_own_parent","behaviour_categories",type_="check")
    op.drop_constraint("ck_behaviour_event_kind","behaviour_categories",type_="check")
    op.drop_constraint("fk_behaviour_parent_code","behaviour_categories",type_="foreignkey")
    for col in ("custom_fields","alternate_shortcuts","event_kind","parent_code"):op.drop_column("behaviour_categories",col)
