"""Research Track visibility and continuity decisions."""
from alembic import op
import sqlalchemy as sa
revision = '1060a1e00001'
down_revision = '1050a1e00001'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('research_track_states',
        sa.Column('id', sa.BigInteger(), primary_key=True),
        sa.Column('track_id', sa.Integer(), sa.ForeignKey('tracks.id', ondelete='CASCADE'), nullable=False),
        sa.Column('track_revision', sa.BigInteger(), nullable=False),
        sa.Column('start_time', sa.Float(), nullable=False),
        sa.Column('end_time', sa.Float(), nullable=False),
        sa.Column('dimension', sa.String(12), nullable=False),
        sa.Column('state', sa.String(24), nullable=False),
        sa.Column('reviewer_id', sa.String(80), nullable=False),
        sa.Column('reason', sa.String(500), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('track_id', 'track_revision', name='uq_research_state_revision'),
        sa.CheckConstraint('track_revision >= 1 AND start_time >= 0 AND end_time >= start_time', name='ck_research_state_interval'),
        sa.CheckConstraint("(dimension = 'visibility' AND state IN ('visible','partially_occluded','fully_occluded','lost','unknown')) OR (dimension = 'identity' AND state IN ('uncertain','confirmed','unknown'))", name='ck_research_state_value'))
    op.create_index('ix_research_track_states_track_id', 'research_track_states', ['track_id'])


def downgrade():
    op.drop_table('research_track_states')
