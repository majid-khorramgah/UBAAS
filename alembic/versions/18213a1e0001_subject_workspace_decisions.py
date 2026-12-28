"""Researcher-defined attributes and identity reorganization decisions."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
revision="18213a1e0001"
down_revision="18212a1e0001"
branch_labels=None
depends_on=None
def upgrade():
    op.add_column("subjects",sa.Column("research_attributes",JSONB(),server_default=sa.text("'{}'::jsonb"),nullable=False))
    op.create_table("subject_workspace_decisions",
        sa.Column("id",sa.BigInteger(),primary_key=True),
        sa.Column("project_id",sa.Integer(),sa.ForeignKey("projects.id",ondelete="CASCADE"),nullable=False),
        sa.Column("operation",sa.String(20),nullable=False),
        sa.Column("payload",JSONB(),nullable=False),
        sa.Column("reviewer_id",sa.String(80),nullable=False),
        sa.Column("reason",sa.String(500),nullable=False),
        sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False))
    op.create_index("ix_subject_workspace_decisions_project_id","subject_workspace_decisions",["project_id"])
def downgrade():
    op.drop_table("subject_workspace_decisions")
    op.drop_column("subjects","research_attributes")
