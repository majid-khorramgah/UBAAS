"""Append-only track state compensation journal."""
from alembic import op
import sqlalchemy as sa
revision = '1071a1e00001'
down_revision = '1070a1e00001'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('track_state_revisions',
        sa.Column('id', sa.BigInteger(), primary_key=True),
        sa.Column('track_id', sa.Integer(), sa.ForeignKey('tracks.id', ondelete='CASCADE'), nullable=False),
        sa.Column('track_revision', sa.BigInteger(), nullable=False),
        sa.Column('target_id', sa.BigInteger(), sa.ForeignKey('research_track_states.id', ondelete='CASCADE'), nullable=False),
        sa.Column('operation', sa.String(4), nullable=False),
        sa.Column('reviewer_id', sa.String(80), nullable=False),
        sa.Column('reason', sa.String(500), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('track_id', 'track_revision', name='uq_state_compensation_revision'),
        sa.CheckConstraint("track_revision >= 1 AND operation IN ('undo','redo')", name='ck_state_compensation_operation'))
    op.create_index('ix_track_state_revisions_track_id', 'track_state_revisions', ['track_id'])


def downgrade():
    op.execute("DO $$ BEGIN IF EXISTS (SELECT 1 FROM track_state_revisions) THEN RAISE EXCEPTION 'State compensation history prevents downgrade'; END IF; END $$")
    op.drop_table('track_state_revisions')
