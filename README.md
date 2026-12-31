# Personal Intelligence Platform

A private app that runs on my own laptop. It is still being built, and nothing here is ready to use.

The first part is a local foundation: sign-in with a password and an authenticator code, file import with a preview, and background jobs that survive a restart. It uses Python 3.14, FastAPI and PostgreSQL 17, and only made-up data so far.

## Run the tests

You need Windows on x64. From the project folder in PowerShell:

```powershell
& .\tools\bootstrap-phase1.ps1
& .\venv\Scripts\python.exe -m pytest -p no:cacheprovider tests
```

The first command downloads pinned, checked copies of Python and PostgreSQL into the project folder and changes no Windows service. The tests start their own temporary database on port 8080 and the app on port 8000. One test also needs an older PostgreSQL 17, so set `PIP_OLDER_POSTGRES_BIN` to its `bin` folder or leave that test out:

```powershell
& .\venv\Scripts\python.exe -m pytest -p no:cacheprovider tests --deselect tests/integration/test_phase1_startup.py::test_old_server_refused_by_api_and_migrations
```
