"""Optional researcher video description; no change to media or annotations."""
from alembic import op
import sqlalchemy as sa
revision = "18216a1e0001"
down_revision = "18213a1e0001"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("videos", sa.Column("description", sa.Text(), nullable=True))

def downgrade():
    op.drop_column("videos", "description")
