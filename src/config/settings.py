
import os
from pathlib import Path

from dotenv import load_dotenv
from src.config.database_isolation import validate_test_environment

PROJECT_ROOT = Path(__file__).resolve().parents[2]

load_dotenv(PROJECT_ROOT / ".env", override=False)

APP_NAME = os.getenv("APP_NAME", "UBAAS")
APP_ENV = os.getenv("APP_ENV", "development")
APP_DEBUG = os.getenv("APP_DEBUG", "true").lower() == "true"

DATABASE_URL = os.getenv("DATABASE_URL", "")

STORAGE_ROOT = Path(
    os.getenv("STORAGE_ROOT", "./data")
)

if not STORAGE_ROOT.is_absolute():
    STORAGE_ROOT = PROJECT_ROOT / STORAGE_ROOT

TEST_MODE = os.getenv("UBAAS_TEST_MODE", "0") == "1"
if TEST_MODE:
    DATABASE_URL, STORAGE_ROOT = validate_test_environment(
        DATABASE_URL, os.getenv("UBAAS_TEST_DATABASE_URL", ""),
        STORAGE_ROOT, os.getenv("UBAAS_TEST_STORAGE_ROOT", ""),
    )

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
