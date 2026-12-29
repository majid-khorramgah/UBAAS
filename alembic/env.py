
from alembic import context
from sqlalchemy import engine_from_config, pool

from src.config.database_isolation import verify_test_connection
from src.database.base import Base
from src.database import models  # noqa: F401

config = context.config

if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    from logging.config import fileConfig
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline():
    from src.config.settings import DATABASE_URL
    context.configure(
        url=DATABASE_URL,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online():
    supplied = config.attributes.get("connection")
    if supplied is not None:
        # The desktop setup uses an explicit connection and outer transaction.
        # Test-mode identity checks remain mandatory for injected connections.
        import os
        if os.environ.get("UBAAS_TEST_MODE") == "1":
            from src.config.settings import DATABASE_URL, TEST_MODE
            if not TEST_MODE:
                raise RuntimeError("Test-mode settings not active")
            verify_test_connection(supplied, DATABASE_URL)
        context.configure(connection=supplied, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()
        return
    from src.config.settings import DATABASE_URL, TEST_MODE
    configuration = config.get_section(
        config.config_ini_section
    )

    configuration["sqlalchemy.url"] = DATABASE_URL

    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        if TEST_MODE:
            verify_test_connection(connection, DATABASE_URL)
            connection.rollback()
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()

    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
