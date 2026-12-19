
from src.config.settings import (
    APP_NAME,
    APP_ENV,
    PROJECT_ROOT,
    create_storage_directories,
)


def main():
    create_storage_directories()

    print("=" * 45)
    print(f"{APP_NAME} - Urban Behaviour Analysis")
    print("=" * 45)
    print(f"Environment: {APP_ENV}")
    print(f"Project root: {PROJECT_ROOT}")
    print("Storage directories: Ready")
    print("UBAAS initialization successful.")


if __name__ == "__main__":
    main()
