import pytest
from src.config.database_isolation import test_database_url as route, separate_url

def test_route_preserves_connection():
    assert route("postgresql+psycopg://user:pw@localhost:5433/ubaas") == "postgresql+psycopg://user:pw@localhost:5433/ubaas_test"

@pytest.mark.parametrize("name", ["ubaas", "postgres", "ubaas_demo", "other"])
def test_explicit_research_refused(name):
    with pytest.raises(ValueError):
        route("", "postgresql://localhost/"+name)

def test_demo_reserved():
    assert separate_url("postgresql://localhost/ubaas", "ubaas_demo").endswith("/ubaas_demo")

def test_storage_isolation():
    from src.config.settings import APP_ENV, STORAGE_ROOT
    assert APP_ENV == "test"
    assert STORAGE_ROOT.name.startswith("ubaas-test-")
