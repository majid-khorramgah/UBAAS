"""Scope segment links, preserve historical location and protect linked bounds."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "1260a1e00001"
down_revision = "1250a1e00001"
branch_labels = None
depends_on = None


def upgrade():
    # Fail closed for pre-existing invalid links; never silently detach/relabel.
    op.execute("""
        DO $$ DECLARE bad integer; BEGIN
            LOCK TABLE videos, spatial_segments, behavioural_events IN SHARE ROW EXCLUSIVE MODE;
            SELECT s.id INTO bad FROM spatial_segments s JOIN videos v ON v.id=s.video_id
            WHERE v.duration IS NULL OR NOT (
                s.start_time >= 0 AND s.end_time > s.start_time AND s.end_time <= v.duration
                AND v.duration < 'Infinity'::float8 AND s.location_name ~ '[^[:space:]]')
            ORDER BY s.id LIMIT 1;
            IF FOUND THEN RAISE EXCEPTION 'Invalid historical segment %; repair explicitly before upgrade', bad; END IF;
            SELECT e.id INTO bad FROM behavioural_events e
            JOIN spatial_segments s ON s.id=e.segment_id JOIN videos v ON v.id=e.video_id
            WHERE e.segment_id IS NOT NULL AND (
                e.video_id <> s.video_id OR e.project_id <> v.project_id
                OR NOT (e.start_time >= s.start_time AND e.end_time <= s.end_time
                        AND e.start_time <= e.end_time AND e.end_time < 'Infinity'::float8)
                OR NOT (s.start_time >= 0 AND s.end_time > s.start_time AND s.end_time < 'Infinity'::float8)
                OR v.duration IS NULL OR NOT (s.end_time <= v.duration AND v.duration < 'Infinity'::float8))
            ORDER BY e.id LIMIT 1;
            IF FOUND THEN RAISE EXCEPTION 'Invalid historical segment link for event %; repair explicitly before upgrade', bad; END IF;
        END $$;
    """)
    op.add_column("behavioural_events", sa.Column("segment_snapshot", JSONB(none_as_null=True)))
    op.create_unique_constraint("uq_segment_id_video", "spatial_segments", ["id", "video_id"])
    op.drop_constraint("behavioural_events_segment_id_fkey", "behavioural_events", type_="foreignkey")
    op.create_foreign_key("fk_event_segment_video", "behavioural_events", "spatial_segments",
                          ["segment_id", "video_id"], ["id", "video_id"], ondelete="NO ACTION",
                          deferrable=True, initially="DEFERRED")
    op.create_index("ix_behavioural_events_segment_id", "behavioural_events", ["segment_id"])
    op.execute("""
        CREATE FUNCTION ubaas_capture_segment_link() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE segment_row spatial_segments%ROWTYPE;
                v_project integer;
                v_duration float8;
        BEGIN
            IF TG_OP='UPDATE' THEN
                IF (OLD.segment_id, OLD.video_id, OLD.project_id, OLD.start_time, OLD.end_time)
                    IS NOT DISTINCT FROM
                   (NEW.segment_id, NEW.video_id, NEW.project_id, NEW.start_time, NEW.end_time) THEN
                    IF NEW.segment_snapshot IS DISTINCT FROM OLD.segment_snapshot THEN
                        RAISE EXCEPTION 'Segment snapshot is managed by the association trigger'
                            USING ERRCODE='23514', CONSTRAINT='ck_event_segment_binding';
                    END IF;
                    RETURN NEW;
                END IF;
                IF (OLD.segment_id IS NOT NULL OR NEW.segment_id IS NOT NULL)
                    AND OLD.validation_status <> 'pending' THEN
                    RAISE EXCEPTION 'Reviewed event segment requires a revision'
                        USING ERRCODE='23514', CONSTRAINT='ck_event_segment_binding';
                END IF;
            END IF;
            IF NEW.segment_id IS NULL THEN NEW.segment_snapshot := NULL; RETURN NEW; END IF;
            -- Touch the parent to serialize association with catalogue edits,
            -- including writers running at repeatable-read isolation.
            UPDATE spatial_segments SET start_time=start_time WHERE id=NEW.segment_id
                RETURNING * INTO segment_row;
            IF NOT FOUND THEN
                RAISE EXCEPTION 'Segment not found for event'
                    USING ERRCODE='23503', CONSTRAINT='fk_event_segment_video';
            END IF;
            SELECT project_id,duration INTO v_project,v_duration FROM videos WHERE id=NEW.video_id;
            IF NOT FOUND OR segment_row.video_id <> NEW.video_id OR v_project <> NEW.project_id
                OR v_duration IS NULL
                OR NOT (segment_row.start_time >= 0 AND segment_row.end_time > segment_row.start_time
                        AND segment_row.end_time <= v_duration AND v_duration < 'Infinity'::float8
                        AND NEW.start_time >= segment_row.start_time AND NEW.end_time <= segment_row.end_time
                        AND NEW.start_time <= NEW.end_time AND NEW.end_time < 'Infinity'::float8) THEN
                RAISE EXCEPTION 'Event must lie inside a segment of its project/video'
                    USING ERRCODE='23514', CONSTRAINT='ck_event_segment_binding';
            END IF;
            NEW.segment_snapshot := jsonb_build_object(
                'segment_id', segment_row.id, 'video_id', segment_row.video_id,
                'start_time', segment_row.start_time, 'end_time', segment_row.end_time,
                'location_name', segment_row.location_name, 'city', segment_row.city, 'country', segment_row.country);
            RETURN NEW;
        END $$;
        CREATE TRIGGER event_segment_binding
        BEFORE INSERT OR UPDATE OF segment_id, video_id, project_id, start_time, end_time, segment_snapshot
        ON behavioural_events FOR EACH ROW EXECUTE FUNCTION ubaas_capture_segment_link();
    """)
    op.execute("""
        CREATE FUNCTION ubaas_validate_segment_catalogue() RETURNS trigger LANGUAGE plpgsql AS $$
        DECLARE v_duration float8;
        BEGIN
            IF TG_OP='UPDATE' THEN
                IF (OLD.video_id, OLD.start_time, OLD.end_time, OLD.location_name, OLD.city, OLD.country)
                    IS NOT DISTINCT FROM
                   (NEW.video_id, NEW.start_time, NEW.end_time, NEW.location_name, NEW.city, NEW.country)
                THEN RETURN NEW; END IF;
                IF OLD.video_id <> NEW.video_id THEN
                    RAISE EXCEPTION 'Segment video cannot change' USING ERRCODE='23514', CONSTRAINT='ck_segment_catalogue';
                END IF;
                IF EXISTS (SELECT 1 FROM behavioural_events WHERE segment_id=OLD.id
                           AND segment_snapshot IS NULL) THEN
                    RAISE EXCEPTION 'Legacy linked events lack segment snapshots'
                        USING ERRCODE='23514', CONSTRAINT='ck_segment_catalogue';
                END IF;
                IF EXISTS (SELECT 1 FROM behavioural_events WHERE segment_id=OLD.id
                           AND (start_time < NEW.start_time OR end_time > NEW.end_time)) THEN
                    RAISE EXCEPTION 'Segment edit would exclude a linked event'
                        USING ERRCODE='23514', CONSTRAINT='ck_segment_catalogue';
                END IF;
            END IF;
            -- Serialize catalogue changes with video-duration changes.
            UPDATE videos SET duration=duration WHERE id=NEW.video_id RETURNING duration INTO v_duration;
            IF NOT FOUND OR v_duration IS NULL OR NOT (
                NEW.start_time >= 0 AND NEW.end_time > NEW.start_time
                AND NEW.end_time <= v_duration AND v_duration < 'Infinity'::float8
            ) OR NOT (NEW.location_name ~ '[^[:space:]]') THEN
                RAISE EXCEPTION 'Invalid segment interval or location for video'
                    USING ERRCODE='23514', CONSTRAINT='ck_segment_catalogue';
            END IF;
            RETURN NEW;
        END $$;
        CREATE TRIGGER segment_catalogue_guard
        BEFORE INSERT OR UPDATE OF video_id, start_time, end_time, location_name, city, country
        ON spatial_segments FOR EACH ROW EXECUTE FUNCTION ubaas_validate_segment_catalogue();
        CREATE FUNCTION ubaas_validate_video_segments() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF (OLD.duration, OLD.project_id) IS NOT DISTINCT FROM (NEW.duration, NEW.project_id)
            THEN RETURN NEW; END IF;
            IF EXISTS (SELECT 1 FROM spatial_segments WHERE video_id=OLD.id) AND (
                OLD.project_id <> NEW.project_id OR NEW.duration IS NULL
                OR NOT (NEW.duration < 'Infinity'::float8)
                OR EXISTS (SELECT 1 FROM spatial_segments WHERE video_id=OLD.id AND end_time > NEW.duration)
            ) THEN RAISE EXCEPTION 'Video change would invalidate spatial segments'
                USING ERRCODE='23514', CONSTRAINT='ck_video_segment_scope';
            END IF;
            RETURN NEW;
        END $$;
        CREATE TRIGGER video_segment_guard BEFORE UPDATE OF duration, project_id ON videos
        FOR EACH ROW EXECUTE FUNCTION ubaas_validate_video_segments();
    """)


def downgrade():
    op.execute("""
        DO $$ BEGIN
            LOCK TABLE videos, spatial_segments, behavioural_events IN ACCESS EXCLUSIVE MODE;
            IF EXISTS (SELECT 1 FROM behavioural_events WHERE segment_snapshot IS NOT NULL)
            THEN RAISE EXCEPTION 'Captured segment history prevents downgrade'; END IF;
        END $$;
    """)
    op.execute("DROP TRIGGER video_segment_guard ON videos")
    op.execute("DROP FUNCTION ubaas_validate_video_segments()")
    op.execute("DROP TRIGGER segment_catalogue_guard ON spatial_segments")
    op.execute("DROP FUNCTION ubaas_validate_segment_catalogue()")
    op.execute("DROP TRIGGER event_segment_binding ON behavioural_events")
    op.execute("DROP FUNCTION ubaas_capture_segment_link()")
    op.drop_index("ix_behavioural_events_segment_id", table_name="behavioural_events")
    op.drop_constraint("fk_event_segment_video", "behavioural_events", type_="foreignkey")
    op.create_foreign_key("behavioural_events_segment_id_fkey", "behavioural_events", "spatial_segments",
                          ["segment_id"], ["id"], ondelete="SET NULL")
    op.drop_constraint("uq_segment_id_video", "spatial_segments", type_="unique")
    op.drop_column("behavioural_events", "segment_snapshot")
