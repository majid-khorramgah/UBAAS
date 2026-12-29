"""Explicit database/storage profile; opt-in persistence, redacted errors."""
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import tempfile
from sqlalchemy.engine import URL, make_url
from .paths import app_home, safe_storage


@dataclass(frozen=True)
class ConnectionProfile:
    url: str = field(repr=False)
    storage: Path

    def __post_init__(self):
        try:
            u = make_url(self.url)
            if u.drivername not in ("postgresql", "postgresql+psycopg"):
                raise ValueError
            if not u.host or not u.database or not u.username or not (1 <= (u.port or 5432) <= 65535):
                raise ValueError
            if u.query:
                # The wizard only supports explicit host/port/role/database.
                # A remote connection must verify the server's certificate.
                if set(u.query) - {"sslmode", "sslrootcert"}:
                    raise ValueError
            if u.host not in ("localhost", "127.0.0.1", "::1") and u.query.get("sslmode") != "verify-full":
                raise ValueError
            u = u.set(drivername="postgresql+psycopg")
        except Exception:
            raise ValueError("Use an explicit PostgreSQL host, database and role. Remote servers require sslmode=verify-full.") from None
        object.__setattr__(self, "url", u.render_as_string(hide_password=False))
        object.__setattr__(self, "storage", safe_storage(self.storage))

    @classmethod
    def from_fields(cls, host, port, database, user, password, storage, sslmode=""):
        query = {"sslmode": sslmode} if sslmode else {}
        return cls(URL.create("postgresql+psycopg", username=user, password=password,
                              host=host, port=port, database=database,
                              query=query).render_as_string(hide_password=False), Path(storage))

    def apply(self):
        os.environ["DATABASE_URL"] = self.url
        os.environ["STORAGE_ROOT"] = str(self.storage)
        os.environ.setdefault("APP_ENV", "desktop")
        os.environ.setdefault("APP_DEBUG", "false")


def load_profile(path):
    path = Path(path)
    if not path.exists():
        return None
    if path.is_symlink() or path.stat().st_size > 65536:
        raise ValueError("Invalid local connection profile")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or set(data) != {"schema", "database_url", "storage_root"} or data["schema"] != 1:
        raise ValueError("Invalid local connection profile")
    return ConnectionProfile(data["database_url"], Path(data["storage_root"]))


def save_profile(path, profile):
    """Atomic replacement. Local plaintext credentials only on explicit consent."""
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.is_symlink():
        raise ValueError("Connection profile cannot be a symbolic link")
    fd, temporary = tempfile.mkstemp(prefix=".connection-", dir=path.parent)
    try:
        if os.name != "nt":
            os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump({"schema": 1, "database_url": profile.url, "storage_root": str(profile.storage)}, file)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def import_env(path):
    from dotenv import dotenv_values
    path = Path(path).resolve()
    values = dotenv_values(path, interpolate=False)
    if not values.get("DATABASE_URL"):
        raise ValueError("The chosen file does not define DATABASE_URL.")
    storage = Path(values.get("STORAGE_ROOT") or "./data").expanduser()
    if not storage.is_absolute():
        storage = path.parent / storage
    return ConnectionProfile(values["DATABASE_URL"], storage)


def environment_profile():
    if not os.environ.get("DATABASE_URL"):
        return None
    return ConnectionProfile(os.environ["DATABASE_URL"],
                             Path(os.environ.get("STORAGE_ROOT") or app_home() / "data"))
