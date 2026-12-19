
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from src.config.settings import DATABASE_URL

if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is not configured.")

engine = create_engine(
    DATABASE_URL,
    echo=False,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
)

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
