from src.database.connection import test_database_connection as check_database_connection

def test_postgresql_connection():
    assert check_database_connection() is True