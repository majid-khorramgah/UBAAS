"""Explicit video membership for researcher subject selection."""
from alembic import op
import sqlalchemy as sa
revision="18211a1e0001"
down_revision="18140a1e0001"
branch_labels=None
depends_on=None

def upgrade():
    op.create_unique_constraint("uq_video_id_project","videos",["id","project_id"])
    op.create_table("subject_video_memberships",
        sa.Column("subject_id",sa.Integer(),primary_key=True),
        sa.Column("video_id",sa.Integer(),primary_key=True),
        sa.Column("project_id",sa.Integer(),nullable=False),
        sa.Column("reviewer_id",sa.String(80),nullable=False),
        sa.Column("reason",sa.String(500),nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.ForeignKeyConstraint(["subject_id","project_id"],["subjects.id","subjects.project_id"],name="fk_membership_subject_project",ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["video_id","project_id"],["videos.id","videos.project_id"],name="fk_membership_video_project",ondelete="CASCADE"))

    from sqlalchemy.dialects.postgresql import JSONB
    op.create_table("ethogram_definition_revisions",
        sa.Column("id",sa.BigInteger(),primary_key=True),
        sa.Column("category_id",sa.Integer(),sa.ForeignKey("behaviour_categories.id",ondelete="CASCADE"),nullable=False),
        sa.Column("definition_version",sa.Integer(),nullable=False),
        sa.Column("before",JSONB(none_as_null=True)),sa.Column("after",JSONB(),nullable=False),
        sa.Column("reviewer_id",sa.String(80),nullable=False),sa.Column("reason",sa.String(500),nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.UniqueConstraint("category_id","definition_version",name="uq_ethogram_history_version"))
    op.create_index("ix_ethogram_definition_revisions_category_id","ethogram_definition_revisions",["category_id"])

    op.create_table("catalogue_deletions",
        sa.Column("id",sa.BigInteger(),primary_key=True),
        sa.Column("entity_kind",sa.String(10),nullable=False),
        sa.Column("entity_id",sa.Integer(),nullable=False),
        sa.Column("project_id",sa.Integer(),nullable=False),
        sa.Column("reviewer_id",sa.String(80),nullable=False),
        sa.Column("reason",sa.String(500),nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False))

def downgrade():
    op.drop_table("catalogue_deletions")
    op.drop_table("ethogram_definition_revisions")
    op.drop_table("subject_video_memberships")
    op.drop_constraint("uq_video_id_project","videos",type_="unique")
