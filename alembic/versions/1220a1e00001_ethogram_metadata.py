"""Editable ethogram metadata and event-time definition snapshots."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
revision = '1220a1e00001'
down_revision = '1160a1e00001'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('behaviour_categories', sa.Column('dimension', sa.String(50), server_default='UNCLASSIFIED', nullable=False))
    op.add_column('behaviour_categories', sa.Column('exclusive_group', sa.String(50)))
    op.add_column('behaviour_categories', sa.Column('definition_version', sa.Integer(), server_default='1', nullable=False))
    op.add_column('behavioural_events', sa.Column('ethogram_snapshot', JSONB(none_as_null=True)))


def downgrade():
    op.execute("""DO $$ BEGIN
    LOCK TABLE behaviour_categories, behavioural_events IN ACCESS EXCLUSIVE MODE;
    IF EXISTS (SELECT 1 FROM behavioural_events WHERE ethogram_snapshot IS NOT NULL)
    OR EXISTS (SELECT 1 FROM behaviour_categories WHERE dimension <> 'UNCLASSIFIED' OR exclusive_group IS NOT NULL OR definition_version <> 1)
    THEN RAISE EXCEPTION 'Ethogram history prevents downgrade'; END IF; END $$""")
    op.drop_column('behavioural_events', 'ethogram_snapshot')
    for name in ('definition_version', 'exclusive_group', 'dimension'):
        op.drop_column('behaviour_categories', name)
