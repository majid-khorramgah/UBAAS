"""Fail-closed test routing. Never create or delete research data here."""
from urllib.parse import urlsplit, urlunsplit

TEST_DATABASE = "ubaas_test"
DEMO_DATABASE = "ubaas_demo"


def database_name(url):
    if not url:
        return ""
    parsed = urlsplit(url)
    if parsed.scheme.split("+")[0] not in ("postgresql", "postgres"):
        raise ValueError("UBAAS requires a PostgreSQL URL")
    return parsed.path.removeprefix("/")


def separate_url(url, name):
    if name not in (TEST_DATABASE, DEMO_DATABASE):
        raise ValueError("Invalid isolated database")
    database_name(url)
    parsed = urlsplit(url)
    return urlunsplit(parsed._replace(path="/" + name))


def test_database_url(production, explicit=""):
    if production and database_name(production) in (TEST_DATABASE, DEMO_DATABASE):
        raise ValueError("Research DATABASE_URL must not point at a reserved database")
    result = explicit or (separate_url(production, TEST_DATABASE) if production else "")
    if result and database_name(result) != TEST_DATABASE:
        raise ValueError("Tests require database ubaas_test; research database refused")
    return result
