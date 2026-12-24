
import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Capture the pytest marker before loading project settings.
_TEST_MODE = os.environ.get("UBAAS_TEST_MODE") == "1"
_TEST_ROOT = os.environ.get("UBAAS_TEST_STORAGE_ROOT")
_TEST_URL = os.environ.get("UBAAS_TEST_DATABASE_URL", "")
load_dotenv(PROJECT_ROOT / ".env", override=False)

APP_NAME = os.getenv("APP_NAME", "UBAAS")
APP_ENV = os.getenv("APP_ENV", "development")
APP_DEBUG = os.getenv("APP_DEBUG", "true").lower() == "true"

DATABASE_URL = os.getenv("DATABASE_URL", "")
if _TEST_MODE:
    from src.config.database_isolation import test_database_url
    DATABASE_URL = test_database_url(DATABASE_URL, _TEST_URL)
    if not _TEST_ROOT:
        raise RuntimeError("Test storage root is required")
    APP_ENV = "test"
elif DATABASE_URL:
    from src.config.database_isolation import database_name, TEST_DATABASE
    if database_name(DATABASE_URL) == TEST_DATABASE:
        raise RuntimeError("Test database is reserved for test mode")

STORAGE_ROOT = Path(
    os.getenv("STORAGE_ROOT", "./data")
)

if _TEST_MODE:
    STORAGE_ROOT = Path(_TEST_ROOT)
if not STORAGE_ROOT.is_absolute():
    STORAGE_ROOT = PROJECT_ROOT / STORAGE_ROOT

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

VIDEO_DIR = STORAGE_ROOT / "videos"
FRAME_DIR = STORAGE_ROOT / "frames"
DATASET_DIR = STORAGE_ROOT / "datasets"
EXPORT_DIR = STORAGE_ROOT / "exports"
CACHE_DIR = STORAGE_ROOT / "cache"


def create_storage_directories() -> None:
    directories = [
        VIDEO_DIR,
        FRAME_DIR,
        DATASET_DIR,
        EXPORT_DIR,
        CACHE_DIR,
    ]

    for directory in directories:
        directory.mkdir(parents=True, exist_ok=True)
