# Personal Intelligence Platform

[![Checks on work/design](https://img.shields.io/github/actions/workflow/status/Het-Buch/Personal-Intelligence-Platform/checks.yml?branch=work%2Fdesign&label=checks%20on%20work%2Fdesign&labelColor=1B1B1B&logo=githubactions&logoColor=white)](https://github.com/Het-Buch/Personal-Intelligence-Platform/actions/workflows/checks.yml?query=branch%3Awork%2Fdesign)
[![Python 3.14](https://img.shields.io/badge/Python-3.14-FFB42B?labelColor=1B1B1B&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.168-FFB42B?labelColor=1B1B1B&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL 17](https://img.shields.io/badge/PostgreSQL-17-FFB42B?labelColor=1B1B1B&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![Source-available licence](https://img.shields.io/badge/licence-source%20available-FFB42B?labelColor=1B1B1B&logo=data:image%2Fsvg%2Bxml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCI%2BPHBhdGggZmlsbD0ibm9uZSIgc3Ryb2tlPSIjZmZmIiBzdHJva2Utd2lkdGg9IjMiIGQ9Ik03IDExVjdhNSA1IDAgMCAxIDEwIDB2NCIvPjxwYXRoIGZpbGw9IiNmZmYiIGQ9Ik00IDExaDE2djExSDR6Ii8%2BPC9zdmc%2B)](LICENSE)

A private assistant that keeps a person's own data on their own laptop. It is planned to cover Indian stocks and IPOs, spending, savings, insurance, loans, entertainment and trips. It runs without a paid service and without sending personal data to a cloud.

**Status:** Phase 1 of 8, the secure foundation, is being built. It has no screens yet and uses only made-up data. The newest work is on the [`work/design`](https://github.com/Het-Buch/Personal-Intelligence-Platform/tree/work/design) branch. `main` holds an earlier part.

## What works now

| Part | What it does |
|---|---|
| Sign-in | Password and authenticator code, sessions that expire and rotate, limits on wrong tries, and recovery codes |
| Data separation | PostgreSQL itself keeps each person's records apart, so a mistake in the app cannot show one person's data to another |
| File import | Reads a price file into a preview, finds duplicates and conflicts, lets the person correct lines, and keeps each row once |
| Background jobs | Run one at a time, survive a crash or a restart, and stop at once when the person says so |
| Notices | Sent at most once, even when the program stops in the middle of sending |
| Error logs | Name the exact file and line of a failure and leave out private text |

## Problems it solves

- **A worker that crashes and comes back late.** Each job has a lease of 60 seconds with a token. An old worker can no longer write once another one has taken over, and the database clock decides.
- **Was it sent or not?** After a crash nobody knows. The app records each attempt before it sends, looks the attempt up afterwards, and closes it so that it cannot be sent later by mistake.
- **The same request twice.** Confirming an import again returns the first receipt and adds nothing. A unique key and one transaction guarantee it.
- **Access that must end at once.** A stop, a recovery or a disabled account ends the authority of all earlier work, also of work that is running.
- **Large files.** An import of 50,000 rows must be read, previewed and saved in less than 60 seconds on an ordinary laptop. A test checks it.

## Built with

Python 3.14, FastAPI, Pydantic, SQLAlchemy, Psycopg 3, Alembic and PostgreSQL 17 with row-level security. Passwords use Argon2id. Windows keeps the authenticator secrets.

## How it is tested

Every push runs the tests on Windows against a real PostgreSQL server, and checks the packages on Linux and macOS. The tests start two workers at once, end programs in the middle of a write, move the clock, try to read another person's data and import made-up files from Hypothesis. Each push is also scanned for secrets, known package problems and unsafe code. Every package is pinned by version and hash.

## Run the tests

The tests run on Windows on x64, from the project folder in PowerShell:

```powershell
& .\tools\bootstrap-phase1.ps1
& .\venv\Scripts\python.exe -m pytest -p no:cacheprovider tests
```

The first command downloads pinned, checked copies of Python and PostgreSQL into the project folder and changes no Windows service. The tests start their own temporary database on port 8080 and the app on port 8000.

One test also needs an older PostgreSQL 17. Set `PIP_OLDER_POSTGRES_BIN` to its `bin` folder, or leave that test out:

```powershell
& .\venv\Scripts\python.exe -m pytest -p no:cacheprovider tests --deselect tests/integration/test_phase1_startup.py::test_old_server_refused_by_api_and_migrations
```

## Licence

Copyright 2026 Het-Buch. You may read, run and learn from this code, and use it to evaluate my work. Ask me before you sell it, publish it elsewhere or use it in a product. The packages it uses keep their own licences. The full terms are in [LICENSE](LICENSE).
