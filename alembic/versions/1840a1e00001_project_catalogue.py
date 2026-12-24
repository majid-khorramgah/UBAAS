"""Non-destructive project catalogue lifecycle."""
from alembic import op
import sqlalchemy as sa

revision = "1840a1e00001"
down_revision = "1270a1e00001"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("projects", sa.Column("catalogue_revision",sa.BigInteger(),nullable=False,server_default=sa.text("1")))
    op.add_column("projects", sa.Column("archived_at",sa.DateTime(timezone=True),nullable=True))

def downgrade():
    op.drop_column("projects","archived_at")
    op.drop_column("projects","catalogue_revision")
