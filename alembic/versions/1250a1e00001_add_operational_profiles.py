"""Opt-in versioned SOCIAL/GROUP protocol and event snapshot shape."""
from alembic import op
import sqlalchemy as sa

revision = "1250a1e00001"
down_revision = "1240a1e00001"
branch_labels = None
depends_on = None

CATEGORY_CHECK = """operational_profile IS NULL OR (
    exclusive_group IS NULL AND (
        (operational_profile = 'SOCIAL_V1' AND code = 'SOCIAL' AND dimension = 'SOCIAL_INTERACTION')
        OR (operational_profile = 'GROUP_V1' AND code = 'GROUP' AND dimension = 'GROUP_MEMBERSHIP')
    )
)"""
EVENT_CHECK = """(
    (ethogram_snapshot->>'operational_profile') IS NULL
    AND (ethogram_snapshot->'operational_evidence') IS NULL
) OR (
    is_multi_subject
    AND COALESCE(
        ((ethogram_snapshot->>'operational_profile') = 'SOCIAL_V1'
         AND (ethogram_snapshot->>'code') = 'SOCIAL'
         AND (ethogram_snapshot->>'dimension') = 'SOCIAL_INTERACTION')
        OR ((ethogram_snapshot->>'operational_profile') = 'GROUP_V1'
         AND (ethogram_snapshot->>'code') = 'GROUP'
         AND (ethogram_snapshot->>'dimension') = 'GROUP_MEMBERSHIP'
         AND end_time > start_time), false)
    AND ((ethogram_snapshot->'operational_evidence'->>'profile')
         = (ethogram_snapshot->>'operational_profile')) IS TRUE
    AND (jsonb_typeof(ethogram_snapshot->'operational_evidence') = 'object') IS TRUE
    AND (CASE WHEN jsonb_typeof(ethogram_snapshot->'operational_evidence'->'cues') = 'array'
              THEN jsonb_array_length(ethogram_snapshot->'operational_evidence'->'cues') > 0
              ELSE false END)
    AND (jsonb_typeof(ethogram_snapshot->'operational_evidence'->'observation') = 'string'
         AND length(btrim(ethogram_snapshot->'operational_evidence'->>'observation')) BETWEEN 1 AND 2000) IS TRUE
)"""


def upgrade():
    op.add_column("behaviour_categories", sa.Column("operational_profile", sa.String(50)))
    op.create_check_constraint("ck_category_operational_profile", "behaviour_categories", CATEGORY_CHECK)
    op.create_check_constraint("ck_event_operational_snapshot", "behavioural_events", EVENT_CHECK)
    # Compare against the live category only on creation/reclassification,
    # never on unrelated updates to historical events.
    op.execute("""
        CREATE FUNCTION ubaas_check_operational_binding() RETURNS trigger
        LANGUAGE plpgsql AS $$
        DECLARE live_profile varchar(50);
        BEGIN
            IF TG_OP = 'UPDATE' THEN
                IF OLD.behaviour_category_id = NEW.behaviour_category_id
                   AND OLD.ethogram_snapshot IS NOT DISTINCT FROM NEW.ethogram_snapshot
                THEN RETURN NEW; END IF;
                IF OLD.ethogram_snapshot->>'operational_profile' IS NOT NULL THEN
                    RAISE EXCEPTION 'Operational evidence snapshot cannot be replaced'
                        USING ERRCODE = '23514', CONSTRAINT = 'ck_event_operational_binding';
                END IF;
            END IF;
            SELECT operational_profile INTO live_profile FROM behaviour_categories
            WHERE id = NEW.behaviour_category_id FOR SHARE;
            IF live_profile IS DISTINCT FROM (NEW.ethogram_snapshot->>'operational_profile') THEN
                RAISE EXCEPTION 'Event snapshot does not match the category operational profile'
                    USING ERRCODE = '23514', CONSTRAINT = 'ck_event_operational_binding';
            END IF;
            RETURN NEW;
        END $$;
        CREATE TRIGGER event_operational_binding
        AFTER INSERT OR UPDATE OF behaviour_category_id, ethogram_snapshot ON behavioural_events
        FOR EACH ROW EXECUTE FUNCTION ubaas_check_operational_binding();
    """)


def downgrade():
    op.execute("""DO $$ BEGIN
        LOCK TABLE behaviour_categories, behavioural_events IN ACCESS EXCLUSIVE MODE;
        IF EXISTS (SELECT 1 FROM behaviour_categories WHERE operational_profile IS NOT NULL)
           OR EXISTS (SELECT 1 FROM behavioural_events
                      WHERE ethogram_snapshot->>'operational_profile' IS NOT NULL)
        THEN RAISE EXCEPTION 'Operational profile history prevents downgrade';
        END IF;
    END $$""")
    op.execute("DROP TRIGGER event_operational_binding ON behavioural_events")
    op.execute("DROP FUNCTION ubaas_check_operational_binding()")
    op.drop_constraint("ck_event_operational_snapshot", "behavioural_events", type_="check")
    op.drop_constraint("ck_category_operational_profile", "behaviour_categories", type_="check")
    op.drop_column("behaviour_categories", "operational_profile")
