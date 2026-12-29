"""Writable per-user paths, independent of the installation and current directory."""
from pathlib import Path
import os
import sys


def resource_root():
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))


def app_home(environ=None, platform=None, home=None):
    environ = os.environ if environ is None else environ
    platform = sys.platform if platform is None else platform
    home = Path.home() if home is None else Path(home)
    if environ.get("UBAAS_HOME"):
        result = Path(environ["UBAAS_HOME"]).expanduser()
        if not result.is_absolute():
            raise ValueError("UBAAS_HOME must be absolute")
        return result.resolve()
    if platform == "win32":
        base = Path(environ.get("LOCALAPPDATA") or home / "AppData" / "Local")
    elif platform == "darwin":
        base = home / "Library" / "Application Support"
    else:
        value = environ.get("XDG_DATA_HOME")
        base = Path(value) if value and Path(value).is_absolute() else home / ".local" / "share"
    return (base / "UBAAS").resolve()


def safe_storage(value, *, frozen=None):
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise ValueError("Select an absolute storage directory.")
    path = path.resolve()
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    if frozen:
        roots = [resource_root().resolve(), Path(sys.executable).resolve().parent]
        if sys.platform == "darwin":
            roots += [p for p in Path(sys.executable).resolve().parents if p.suffix == ".app"]
        if any(path == r or path.is_relative_to(r) for r in roots):
            raise ValueError("Use a data directory outside the installed application.")
    return path


def config_path():
    return app_home() / "connection.json"
