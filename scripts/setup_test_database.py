"""Create the dedicated test database if missing, then upgrade ONLY that database."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from src.config.database_isolation import test_database_url

def main():
    root = Path(__file__).resolve().parents[1]
    config = dotenv_values(root / ".env")
    prod = os.getenv("DATABASE_URL") or config.get("DATABASE_URL") or ""
    url = test_database_url(prod, os.getenv("UBAAS_TEST_DATABASE_URL", ""))
    if not url:
        raise RuntimeError("Configure DATABASE_URL or UBAAS_TEST_DATABASE_URL first")
    from sqlalchemy.engine import make_url
    admin = make_url(url).set(database="postgres")
    engine = create_engine(admin, isolation_level="AUTOCOMMIT")
    try:
        with engine.connect() as conn:
            if not conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": "ubaas_test"}):
                conn.execute(text('CREATE DATABASE "ubaas_test"'))
    finally:
        engine.dispose()
    with tempfile.TemporaryDirectory(prefix="ubaas-test-setup-") as storage:
        env = dict(os.environ, UBAAS_TEST_MODE="1", UBAAS_TEST_DATABASE_URL=url, UBAAS_TEST_STORAGE_ROOT=storage)
        subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=root, env=env, check=True)
    print("Dedicated test database ready. Research data untouched.")

if __name__ == "__main__":
    main()
