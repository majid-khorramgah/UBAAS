"""Validate the schema before opening a desktop workspace; no silent migrations."""
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool
from alembic.config import Config
from alembic.script import ScriptDirectory
from alembic.runtime.migration import MigrationContext
from alembic import command
from .paths import resource_root
from .version import DB_HEAD


def migration_config():
    root = resource_root()
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "alembic").replace("%", "%%"))
    cfg.attributes["configure_logger"] = False
    if ScriptDirectory.from_config(cfg).get_heads() != [DB_HEAD]:
        raise RuntimeError("Bundled migration head does not match this release")
    return cfg


def schema_state(connection, profile):
    expected = make_url(profile.url)
    db, user, schema = connection.execute(text(
        "SELECT current_database(), current_user, current_schema()")).one()
    if (db, user, schema) != (expected.database, expected.username, "public"):
        raise ValueError("Unexpected database, role, or schema (public is required).")
    # Use exact revision IDs and do not initialize an unrelated nonempty schema.
    heads = MigrationContext.configure(connection).get_current_heads()
    if heads == (DB_HEAD,):
        return "ready"
    if heads:
        return "incompatible"
    count = connection.execute(text(
        "SELECT count(*) FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n "
        "ON n.oid=c.relnamespace WHERE n.nspname='public'")).scalar_one()
    return "empty" if count == 0 else "incompatible"


def check_database(profile, *, initialize=False):
    """Initialise only an empty, explicitly chosen public schema, within one transaction."""
    cfg = migration_config()
    engine = create_engine(profile.url, poolclass=NullPool, connect_args={"connect_timeout": 5})
    try:
        with engine.begin() as conn:
            if initialize:
                conn.execute(text("SELECT pg_advisory_xact_lock(228218216)"))
            state = schema_state(conn, profile)
            if initialize and state == "empty":
                cfg.attributes["connection"] = conn
                command.upgrade(cfg, DB_HEAD)
                state = schema_state(conn, profile)
                if state != "ready":
                    raise RuntimeError("Migration did not reach the expected revision")
            return state
    finally:
        engine.dispose()
