"""Before collection, force test-mode configuration for the whole pytest process."""
import os

os.environ["UBAAS_TEST_MODE"] = "1"
# Keeping native UI tests separate is intentional; explicit override is supported.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

def pytest_configure(config):
    import pytest
    from src.config.database_isolation import IsolationError, verify_test_connection
    try:
        from src.config import settings
        if not settings.TEST_MODE:
            raise IsolationError("Settings imported before pytest isolation.")
        from src.database.connection import engine
        with engine.connect() as conn:
            verify_test_connection(conn, settings.DATABASE_URL)
    except Exception as exc:
        # Never include credentials/DSN or exception arguments in this message.
        raise pytest.UsageError(
            "UBAAS test isolation failed. Configure a separate migrated test database and storage. "
            f"Failure type: {type(exc).__name__}. See docs/PHASE_18_1_ISOLATION.md."
        ) from None
