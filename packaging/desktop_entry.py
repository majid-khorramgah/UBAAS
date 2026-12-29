"""PyInstaller entry point (avoid freezing the source's CLI-only main.py)."""
from src.desktop_release.launcher import main

if __name__ == "__main__":
    raise SystemExit(main())
