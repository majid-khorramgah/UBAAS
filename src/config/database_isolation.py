"""Fail-closed test environment configuration; no data deletion or DB creation."""
import re
from pathlib import Path
from urllib.parse import urlsplit, unquote


class IsolationError(RuntimeError):
    pass


def target(url):
    try:
        parts = urlsplit(url)
        if parts.scheme not in ("postgresql", "postgresql+psycopg"):
            raise ValueError
        db = unquote(parts.path.removeprefix("/"))
        user = unquote(parts.username or "")
        if not db or not user or "/" in db or not parts.hostname or parts.query or parts.fragment:
            raise ValueError
        port = parts.port or 5432
        return parts.hostname.lower(), port, db, user
    except (ValueError, TypeError, AttributeError) as exc:
        raise IsolationError("Use an explicit PostgreSQL URL with host, user and database, without URL options.") from exc


def validate_test_environment(live_url, test_url, live_root, test_root):
    if not live_url or not test_url or not test_root:
        raise IsolationError("Set production DATABASE_URL plus UBAAS_TEST_DATABASE_URL and UBAAS_TEST_STORAGE_ROOT explicitly.")
    live, test = target(live_url), target(test_url)
    if not re.fullmatch(r"ubaas_test_[a-z0-9_]+", test[2]) or not re.fullmatch(r"ubaas_test_[a-z0-9_]+", test[3]):
        raise IsolationError("Test database and role must begin with ubaas_test_.")
    if test[2] == live[2] or test[3] == live[3]:
        raise IsolationError("Test database and PostgreSQL role must differ from production.")
    # Require explicit separate storage; resolve symlinks and reject ancestors.
    normal, isolated = Path(live_root).expanduser().resolve(), Path(test_root).expanduser().resolve()
    if normal == isolated or normal in isolated.parents or isolated in normal.parents:
        raise IsolationError("Test storage must be a separate directory, not inside or above production storage.")
    return test_url, isolated


def verify_test_connection(connection, url):
    """SQLAlchemy Connection; compare actual PostgreSQL identity before writes."""
    from sqlalchemy import text
    expected = target(url)
    row = connection.execute(text("SELECT current_database(), current_user")).one()
    if tuple(row) != (expected[2], expected[3]):
        raise IsolationError("Unexpected server database or role in test mode.")
