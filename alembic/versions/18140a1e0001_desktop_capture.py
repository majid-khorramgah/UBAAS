"""Desktop manual Track capture lifecycle."""
from alembic import op
import sqlalchemy as sa
revision="18140a1e0001"
down_revision="1850a1e00001"
branch_labels=None
depends_on=None
def upgrade():
    op.create_table("desktop_track_captures",
        sa.Column("track_id",sa.Integer(),sa.ForeignKey("tracks.id",ondelete="CASCADE"),primary_key=True),
        sa.Column("first_frame",sa.BigInteger(),nullable=False),
        sa.Column("last_observed_frame",sa.BigInteger(),nullable=False),
        sa.Column("started_by",sa.String(80),nullable=False),
        sa.Column("end_frame",sa.BigInteger()),sa.Column("end_reason",sa.String(20)),sa.Column("ended_by",sa.String(80)),
        sa.CheckConstraint("first_frame>=0 AND last_observed_frame>=first_frame",name="ck_desktop_capture_frame"),
        sa.CheckConstraint("(end_frame IS NULL AND end_reason IS NULL AND ended_by IS NULL) OR (end_frame IS NOT NULL AND end_reason IS NOT NULL AND end_frame>=last_observed_frame AND end_reason IN ('exited','lost','video_ended','manual_stop') AND ended_by IS NOT NULL)",name="ck_desktop_capture_end"))
def downgrade():op.drop_table("desktop_track_captures")
