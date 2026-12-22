"""Support append-only multi-point recovery revisions."""
from alembic import op
import sqlalchemy as sa

revision = "1160a1e00001"
down_revision = "1150a1e00001"
branch_labels = None
depends_on = None

TABLE = "trajectory_point_revisions"


def upgrade():
    op.add_column(TABLE, sa.Column("recovered_from_revision", sa.BigInteger(), nullable=True))
    op.drop_constraint("ck_trajectory_history_operation", TABLE, type_="check")
    op.create_check_constraint("ck_trajectory_history_operation", TABLE,
                               "operation IN ('create','move','delete','restore','recover')")
    op.create_check_constraint("ck_trajectory_history_recovery", TABLE,
        "(operation = 'recover' AND recovered_from_revision IS NOT NULL AND recovered_from_revision >= 0 AND recovered_from_revision < trajectory_revision) OR "
        "(operation <> 'recover' AND recovered_from_revision IS NULL)")


def downgrade():
    op.execute("""DO $$ BEGIN
        LOCK TABLE trajectory_point_revisions IN ACCESS EXCLUSIVE MODE;
        IF EXISTS (SELECT 1 FROM trajectory_point_revisions WHERE operation = 'recover') THEN
            RAISE EXCEPTION 'Trajectory recovery history prevents downgrade';
        END IF;
    END $$""")
    op.drop_constraint("ck_trajectory_history_recovery", TABLE, type_="check")
    op.drop_constraint("ck_trajectory_history_operation", TABLE, type_="check")
    op.create_check_constraint("ck_trajectory_history_operation", TABLE,
                               "operation IN ('create','move','delete','restore')")
    op.drop_column(TABLE, "recovered_from_revision")
