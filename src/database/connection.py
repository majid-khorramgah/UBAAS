
from sqlalchemy import create_engine, text, event
from sqlalchemy.orm import sessionmaker

from src.config.settings import DATABASE_URL, TEST_MODE
from src.config.database_isolation import IsolationError, target

if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is not configured.")

engine = create_engine(
    DATABASE_URL,
    echo=False,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
)

if TEST_MODE:
    @event.listens_for(engine, "connect")
    def _verify_test_target(dbapi_connection, _):
        expected = target(DATABASE_URL)
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("SELECT current_database(), current_user")
            if tuple(cursor.fetchone()) != (expected[2], expected[3]):
                raise IsolationError("Unexpected database or role.")
        finally:
            cursor.close()
            dbapi_connection.rollback()

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False,
)


def test_database_connection() -> bool:
    try:
        with engine.connect() as connection:
            result = connection.execute(
                text("SELECT version();")
            )
            print("PostgreSQL connection successful.")
            print(result.scalar())
        return True

    except Exception as error:
        print(f"Database connection failed: {error}")
        return False
