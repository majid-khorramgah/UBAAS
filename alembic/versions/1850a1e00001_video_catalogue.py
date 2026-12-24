"""Non-destructive video archive and content identity."""
from alembic import op
import sqlalchemy as sa
revision = "1850a1e00001"
down_revision = "1840a1e00001"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("videos",sa.Column("catalogue_revision",sa.BigInteger(),nullable=False,server_default=sa.text("1")))
    op.add_column("videos",sa.Column("archived_at",sa.DateTime(timezone=True),nullable=True))
    op.add_column("videos",sa.Column("content_sha256",sa.String(64),nullable=True))

def downgrade():
    op.drop_column("videos","content_sha256")
    op.drop_column("videos","archived_at")
    op.drop_column("videos","catalogue_revision")
