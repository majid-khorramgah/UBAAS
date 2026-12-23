
from sqlalchemy import inspect

from src.database.connection import engine


EXPECTED_TABLES = {
    "projects",
    "videos",
    "spatial_segments",
    "subjects",
    "tracks",
    "behaviour_categories",
    "behavioural_events",
    "event_subjects",
    "alembic_version",
}


def test_core_database_tables_exist():
    inspector = inspect(engine)

    actual_tables = set(inspector.get_table_names())

    missing_tables = EXPECTED_TABLES - actual_tables

    assert not missing_tables, (
        f"Missing database tables: {missing_tables}"
    )
