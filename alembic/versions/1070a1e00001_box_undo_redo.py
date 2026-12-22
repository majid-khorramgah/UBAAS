"""Allow compensating bounding box revisions."""
from alembic import op
revision = '1070a1e00001'
down_revision = '1060a1e00001'
branch_labels = None
depends_on = None

def upgrade():
    op.drop_constraint('ck_box_history_operation', 'bounding_box_revisions', type_='check')
    op.create_check_constraint('ck_box_history_operation', 'bounding_box_revisions', "revision >= 1 AND operation IN ('create','correct','delete','restore','undo','redo')")

def downgrade():
    # Refuse downgrade rather than destroy audit history.
    op.execute("DO $$ BEGIN IF EXISTS (SELECT 1 FROM bounding_box_revisions WHERE operation IN ('undo','redo')) THEN RAISE EXCEPTION 'Undo/redo history prevents downgrade'; END IF; END $$")
    op.drop_constraint('ck_box_history_operation', 'bounding_box_revisions', type_='check')
    op.create_check_constraint('ck_box_history_operation', 'bounding_box_revisions', "revision >= 1 AND operation IN ('create','correct','delete','restore')")
