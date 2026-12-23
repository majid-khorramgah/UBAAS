"""Managed annotation lifecycle and append-only revision journal."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "1270a1e00001"
down_revision = "1260a1e00001"
branch_labels = None
depends_on = None

# Preserve the existing profile rule except during a scoped managed correction.
def _profile_binding(managed):
    exception = (" AND NOT (NEW.revision > 0 AND "
                 "current_setting('ubaas.annotation_revision_event',true) IS NOT DISTINCT FROM NEW.id::text)") if managed else ""
    op.execute(f"""
        CREATE OR REPLACE FUNCTION ubaas_check_operational_binding() RETURNS trigger
        LANGUAGE plpgsql AS $$
        DECLARE live_profile varchar(50);
        BEGIN
            IF TG_OP = 'UPDATE' THEN
                IF OLD.behaviour_category_id = NEW.behaviour_category_id
                   AND OLD.ethogram_snapshot IS NOT DISTINCT FROM NEW.ethogram_snapshot
                THEN RETURN NEW; END IF;
                IF OLD.ethogram_snapshot->>'operational_profile' IS NOT NULL {exception} THEN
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
    """)


def upgrade():
    op.add_column("behavioural_events", sa.Column("revision", sa.Integer(), server_default="0", nullable=False))
    op.create_check_constraint("ck_event_revision_nonnegative", "behavioural_events", "revision >= 0")
    op.create_table("behaviour_event_revisions",
        sa.Column("event_id", sa.Integer(), sa.ForeignKey("behavioural_events.id", ondelete="RESTRICT"), primary_key=True),
        sa.Column("revision", sa.Integer(), primary_key=True),
        sa.Column("action", sa.String(20), nullable=False),
        sa.Column("actor", sa.String(200), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("before_state", JSONB(none_as_null=True)),
        sa.Column("after_state", JSONB(none_as_null=True), nullable=False),
        sa.Column("source_revision", sa.Integer()),
        sa.Column("recorded_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("revision > 0", name="ck_behaviour_revision_positive"),
        sa.CheckConstraint("action IN ('submit','adopt','approve','reject','correct','restore')", name="ck_behaviour_revision_action"),
        sa.CheckConstraint("length(btrim(actor)) > 0 AND length(btrim(reason)) > 0", name="ck_behaviour_revision_metadata"),
        sa.CheckConstraint("jsonb_typeof(after_state) = 'object' AND (before_state IS NULL OR jsonb_typeof(before_state) = 'object')", name="ck_behaviour_revision_state"),
        sa.CheckConstraint("(action = 'restore' AND source_revision IS NOT NULL AND source_revision > 0 AND source_revision < revision) OR (action <> 'restore' AND source_revision IS NULL)", name="ck_behaviour_revision_source"),
    )
    op.execute("""
        CREATE FUNCTION ubaas_behaviour_state(target integer) RETURNS jsonb
        LANGUAGE sql STABLE AS $$
            SELECT (to_jsonb(e) - 'created_at' - 'updated_at') ||
                jsonb_build_object('participant_ids', COALESCE(
                    (SELECT jsonb_agg(s.subject_id ORDER BY s.subject_id)
                     FROM event_subjects s WHERE s.event_id=e.id), '[]'::jsonb))
            FROM behavioural_events e WHERE e.id=target
        $$;
        CREATE FUNCTION ubaas_guard_behaviour_revision() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP='DELETE' THEN
                IF OLD.revision > 0 THEN RAISE EXCEPTION 'Managed event history cannot be deleted'
                    USING ERRCODE='23514'; END IF;
                RETURN OLD;
            END IF;
            IF TG_OP='INSERT' THEN
                IF NEW.revision <> 0 THEN RAISE EXCEPTION 'New event must begin unmanaged'
                    USING ERRCODE='23514'; END IF;
                RETURN NEW;
            END IF;
            IF (to_jsonb(OLD)-'updated_at') IS NOT DISTINCT FROM (to_jsonb(NEW)-'updated_at')
                THEN RETURN NEW; END IF;
            IF OLD.revision > 0 OR NEW.revision > 0 THEN
                IF current_setting('ubaas.annotation_revision_event',true) IS DISTINCT FROM OLD.id::text
                    OR NEW.revision < OLD.revision OR NEW.revision > OLD.revision + 1
                    OR (OLD.id,OLD.project_id,OLD.video_id,OLD.created_at) IS DISTINCT FROM
                       (NEW.id,NEW.project_id,NEW.video_id,NEW.created_at) THEN
                    RAISE EXCEPTION 'Managed event requires an audited revision' USING ERRCODE='23514';
                END IF;
            END IF;
            RETURN NEW;
        END $$;
        CREATE TRIGGER a_behaviour_revision_guard BEFORE INSERT OR UPDATE OR DELETE
            ON behavioural_events FOR EACH ROW EXECUTE FUNCTION ubaas_guard_behaviour_revision();
        CREATE FUNCTION ubaas_guard_revision_membership() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE target integer; ver integer; ids integer[];
        BEGIN
            IF TG_OP='INSERT' THEN ids := ARRAY[NEW.event_id];
            ELSIF TG_OP='DELETE' THEN ids := ARRAY[OLD.event_id];
            ELSE ids := ARRAY[OLD.event_id,NEW.event_id]; END IF;
            FOR target IN SELECT DISTINCT x FROM unnest(ids) AS u(x) ORDER BY x LOOP
                SELECT revision INTO ver FROM behavioural_events WHERE id=target FOR UPDATE;
                IF ver > 0 AND current_setting('ubaas.annotation_revision_event',true)
                    IS DISTINCT FROM target::text THEN
                    RAISE EXCEPTION 'Managed membership requires an audited revision' USING ERRCODE='23514';
                END IF;
            END LOOP;
            IF TG_OP='DELETE' THEN RETURN OLD; END IF; RETURN NEW;
        END $$;
        CREATE TRIGGER a_behaviour_membership_guard BEFORE INSERT OR UPDATE OR DELETE
            ON event_subjects FOR EACH ROW EXECUTE FUNCTION ubaas_guard_revision_membership();
        CREATE FUNCTION ubaas_guard_behaviour_journal() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE previous jsonb;
        BEGIN
            IF TG_OP <> 'INSERT' THEN RAISE EXCEPTION 'Annotation history is append-only' USING ERRCODE='23514'; END IF;
            IF current_setting('ubaas.annotation_revision_event',true) IS DISTINCT FROM NEW.event_id::text
                OR NEW.after_state IS DISTINCT FROM ubaas_behaviour_state(NEW.event_id)
                OR (NEW.after_state->>'revision')::integer IS DISTINCT FROM NEW.revision THEN
                RAISE EXCEPTION 'Journal state must match current managed event' USING ERRCODE='23514';
            END IF;
            IF NEW.revision=1 THEN
                IF NEW.action NOT IN ('submit','adopt')
                    OR (NEW.action='submit' AND NEW.before_state IS NOT NULL)
                    OR (NEW.action='adopt' AND (NEW.before_state IS NULL OR
                        (NEW.before_state->>'revision')::integer IS DISTINCT FROM 0)) THEN
                    RAISE EXCEPTION 'Invalid initial journal record' USING ERRCODE='23514';
                END IF;
            ELSE
                SELECT after_state INTO previous FROM behaviour_event_revisions
                    WHERE event_id=NEW.event_id AND revision=NEW.revision-1;
                IF NOT FOUND OR previous IS DISTINCT FROM NEW.before_state OR NEW.action IN ('submit','adopt') THEN
                    RAISE EXCEPTION 'Invalid revision chain' USING ERRCODE='23514';
                END IF;
            END IF;
            IF NEW.action='restore' AND NOT EXISTS (
                SELECT 1 FROM behaviour_event_revisions WHERE event_id=NEW.event_id AND revision=NEW.source_revision
            ) THEN RAISE EXCEPTION 'Missing restore source' USING ERRCODE='23514'; END IF;
            IF NEW.after_state->>'validation_status' IS DISTINCT FROM
                (CASE NEW.action WHEN 'approve' THEN 'approved' WHEN 'reject' THEN 'rejected' ELSE 'pending' END)
                OR (NEW.action IN ('approve','reject') AND NEW.before_state->>'validation_status' IS DISTINCT FROM 'pending') THEN
                RAISE EXCEPTION 'Invalid journal status transition' USING ERRCODE='23514';
            END IF;
            RETURN NEW;
        END $$;
        CREATE TRIGGER behaviour_journal_guard BEFORE INSERT OR UPDATE OR DELETE
            ON behaviour_event_revisions FOR EACH ROW EXECUTE FUNCTION ubaas_guard_behaviour_journal();
        CREATE FUNCTION ubaas_assert_behaviour_revision() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE actual jsonb; recorded jsonb; ver integer;
        BEGIN
            SELECT revision INTO ver FROM behavioural_events WHERE id=NEW.id;
            IF NOT FOUND OR ver=0 THEN RETURN NULL; END IF;
            actual := ubaas_behaviour_state(NEW.id);
            SELECT after_state INTO recorded FROM behaviour_event_revisions
                WHERE event_id=NEW.id AND revision=ver;
            IF recorded IS DISTINCT FROM actual THEN
                RAISE EXCEPTION 'Managed annotation has no matching journal snapshot' USING ERRCODE='23514';
            END IF;
            RETURN NULL;
        END $$;
        CREATE CONSTRAINT TRIGGER behaviour_revision_integrity AFTER INSERT OR UPDATE ON behavioural_events
            DEFERRABLE INITIALLY DEFERRED FOR EACH ROW EXECUTE FUNCTION ubaas_assert_behaviour_revision();
    """)
    _profile_binding(True)


def downgrade():
    op.execute("""DO $$ BEGIN
        LOCK TABLE behavioural_events, behaviour_event_revisions IN ACCESS EXCLUSIVE MODE;
        IF EXISTS (SELECT 1 FROM behaviour_event_revisions) OR EXISTS (SELECT 1 FROM behavioural_events WHERE revision>0)
        THEN RAISE EXCEPTION 'Annotation revision history prevents downgrade'; END IF;
    END $$""")
    _profile_binding(False)
    op.execute("""
        DROP TRIGGER behaviour_revision_integrity ON behavioural_events;
        DROP TRIGGER behaviour_journal_guard ON behaviour_event_revisions;
        DROP TRIGGER a_behaviour_membership_guard ON event_subjects;
        DROP TRIGGER a_behaviour_revision_guard ON behavioural_events;
        DROP FUNCTION ubaas_assert_behaviour_revision();
        DROP FUNCTION ubaas_guard_behaviour_journal();
        DROP FUNCTION ubaas_guard_revision_membership();
        DROP FUNCTION ubaas_guard_behaviour_revision();
        DROP FUNCTION ubaas_behaviour_state(integer);
    """)
    op.drop_table("behaviour_event_revisions")
    op.drop_constraint("ck_event_revision_nonnegative", "behavioural_events", type_="check")
    op.drop_column("behavioural_events", "revision")
