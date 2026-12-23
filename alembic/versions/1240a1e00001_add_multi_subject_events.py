"""Multi-subject event membership with scoped FKs and deferred cardinality."""
from alembic import op
import sqlalchemy as sa

revision = "1240a1e00001"
down_revision = "1220a1e00001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("behavioural_events", sa.Column(
        "is_multi_subject", sa.Boolean(), server_default=sa.text("false"), nullable=False))
    op.create_unique_constraint("uq_subject_id_project", "subjects", ["id", "project_id"])
    op.create_unique_constraint("uq_event_id_project", "behavioural_events", ["id", "project_id"])
    op.create_check_constraint(
        "ck_event_multi_subject_no_primary", "behavioural_events",
        "NOT is_multi_subject OR (subject_id IS NULL AND track_id IS NULL)",
    )
    op.create_table(
        "event_subjects",
        sa.Column("event_id", sa.Integer(), nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("event_id", "subject_id"),
        sa.ForeignKeyConstraint(
            ["event_id", "project_id"], ["behavioural_events.id", "behavioural_events.project_id"],
            name="fk_event_subject_event_project", ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["subject_id", "project_id"], ["subjects.id", "subjects.project_id"],
            name="fk_event_subject_subject_project", ondelete="NO ACTION",
            deferrable=True, initially="DEFERRED"),
    )
    op.create_index("ix_event_subjects_subject_id", "event_subjects", ["subject_id"])

    # Serialize writers of membership by writing the parent row, including at
    # repeatable-read isolation. Cascade deletion can find the parent absent.
    op.execute("""
        CREATE FUNCTION ubaas_touch_membership_parent() RETURNS trigger
        LANGUAGE plpgsql AS $$
        DECLARE parent_ids integer[];
                parent_id integer;
        BEGIN
            IF TG_OP = 'INSERT' THEN parent_ids := ARRAY[NEW.event_id];
            ELSIF TG_OP = 'DELETE' THEN parent_ids := ARRAY[OLD.event_id];
            ELSE parent_ids := ARRAY[OLD.event_id, NEW.event_id];
            END IF;
            FOR parent_id IN SELECT DISTINCT x FROM unnest(parent_ids) AS u(x) ORDER BY x
            LOOP
                UPDATE behavioural_events SET is_multi_subject = is_multi_subject
                WHERE id = parent_id;
            END LOOP;
            IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
            RETURN NEW;
        END $$;
        CREATE TRIGGER event_subjects_touch_parent
        BEFORE INSERT OR UPDATE OR DELETE ON event_subjects
        FOR EACH ROW EXECUTE FUNCTION ubaas_touch_membership_parent();
    """)
    op.execute("""
        CREATE FUNCTION ubaas_assert_event_membership(target_id integer) RETURNS void
        LANGUAGE plpgsql AS $$
        DECLARE shared boolean;
                members bigint;
        BEGIN
            SELECT is_multi_subject INTO shared FROM behavioural_events WHERE id = target_id;
            IF NOT FOUND THEN RETURN; END IF;
            SELECT count(*) INTO members FROM event_subjects WHERE event_id = target_id;
            IF (shared AND members < 2) OR (NOT shared AND members <> 0) THEN
                RAISE EXCEPTION 'Invalid event membership for event %', target_id
                    USING ERRCODE = '23514', CONSTRAINT = 'ck_event_subject_cardinality';
            END IF;
        END $$;
        CREATE FUNCTION ubaas_check_event_membership() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            PERFORM ubaas_assert_event_membership(NEW.id);
            RETURN NULL;
        END $$;
        CREATE FUNCTION ubaas_check_subject_membership() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP <> 'INSERT' THEN
                PERFORM ubaas_assert_event_membership(OLD.event_id);
            END IF;
            IF TG_OP <> 'DELETE' THEN
                PERFORM ubaas_assert_event_membership(NEW.event_id);
            END IF;
            RETURN NULL;
        END $$;
        CREATE CONSTRAINT TRIGGER event_membership_integrity
        AFTER INSERT OR UPDATE ON behavioural_events
        DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
        EXECUTE FUNCTION ubaas_check_event_membership();
        CREATE CONSTRAINT TRIGGER subject_membership_integrity
        AFTER INSERT OR UPDATE OR DELETE ON event_subjects
        DEFERRABLE INITIALLY DEFERRED FOR EACH ROW
        EXECUTE FUNCTION ubaas_check_subject_membership();
    """)


def downgrade():
    op.execute("""
        DO $$ BEGIN
            LOCK TABLE subjects, behavioural_events, event_subjects IN ACCESS EXCLUSIVE MODE;
            IF EXISTS (SELECT 1 FROM event_subjects)
               OR EXISTS (SELECT 1 FROM behavioural_events WHERE is_multi_subject)
            THEN RAISE EXCEPTION 'Multi-subject history prevents downgrade';
            END IF;
        END $$;
    """)
    op.execute("DROP TRIGGER subject_membership_integrity ON event_subjects")
    op.execute("DROP TRIGGER event_subjects_touch_parent ON event_subjects")
    op.execute("DROP TRIGGER event_membership_integrity ON behavioural_events")
    op.execute("DROP FUNCTION ubaas_check_subject_membership()")
    op.execute("DROP FUNCTION ubaas_check_event_membership()")
    op.execute("DROP FUNCTION ubaas_assert_event_membership(integer)")
    op.execute("DROP FUNCTION ubaas_touch_membership_parent()")
    op.drop_index("ix_event_subjects_subject_id", table_name="event_subjects")
    op.drop_table("event_subjects")
    op.drop_constraint("ck_event_multi_subject_no_primary", "behavioural_events", type_="check")
    op.drop_constraint("uq_event_id_project", "behavioural_events", type_="unique")
    op.drop_constraint("uq_subject_id_project", "subjects", type_="unique")
    op.drop_column("behavioural_events", "is_multi_subject")
