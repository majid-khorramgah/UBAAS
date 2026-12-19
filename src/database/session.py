
from contextlib import contextmanager
from typing import Generator

from sqlalchemy.orm import Session

from src.database.connection import SessionLocal


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    """
    Provides a transactional database session.

    - Commits when the operation succeeds.
    - Rolls back when an exception occurs.
    - Always closes the session.
    """
    session = SessionLocal()

    try:
        yield session
        session.commit()

    except Exception:
        session.rollback()
        raise

    finally:
        session.close()
