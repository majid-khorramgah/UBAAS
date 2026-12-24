"""Non-destructive workspace archival flags."""
import sqlalchemy as sa
from alembic import op

revision = "1822a1e00001"
down_revision = "1270a1e00001"
branch_labels = None
depends_on = None

def upgrade():
    for table in ("projects", "videos"):
        op.add_column(table, sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.false()))

def downgrade():
    for table in ("videos", "projects"):
        op.drop_column(table, "is_archived")
