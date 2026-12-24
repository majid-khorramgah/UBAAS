# Phase 18.1 — Test database and storage isolation

Pytest now fails before collection unless the dedicated PostgreSQL database and
role are explicitly configured and independently verified. Test URLs must name
a database and role beginning with `ubaas_test_`, distinct from production.
The dedicated storage directory cannot equal, contain or be contained by production
storage. SQLAlchemy verifies the real server database and role on each new
test connection; Alembic checks its online test connection. Environment overrides
take precedence over .env; no production credential is copied into test config.

PowerShell (one-time, choose a strong URL-safe password, never commit it):

```powershell
$env:UBAAS_TEST_PASSWORD = "<your-test-password>"
docker compose -p ubaas-tests -f docker-compose.test.yml up -d --wait
$env:UBAAS_TEST_DATABASE_URL = "postgresql+psycopg://ubaas_test_user:$($env:UBAAS_TEST_PASSWORD)@127.0.0.1:5434/ubaas_test_db"
$env:UBAAS_TEST_STORAGE_ROOT = "E:\UBAAS_test_data"
$env:UBAAS_TEST_MODE = "1"
python -m alembic upgrade head
python -m alembic check
Remove-Item Env:UBAAS_TEST_MODE
python -m pytest tests/test_phase18_workspace.py tests/test_phase18_isolation.py -q
```

Your normal .env DATABASE_URL must still reference the production database.
Do not set UBAAS_TEST_MODE when launching the desktop application. Use the same
test environment variables in new PowerShell sessions. No truncation or database
deletion is performed. The test Docker service is separate from main/CVAT; do
not use docker compose down -v. Offscreen is the default pytest Qt platform,
not a fix or certification for the native Windows COM issue. Native smoke:
explicitly set QT_QPA_PLATFORM=windows in a separate session when warranted.
