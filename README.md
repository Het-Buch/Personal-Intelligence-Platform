# Personal Intelligence Platform

[![Checks on work/design](https://img.shields.io/github/actions/workflow/status/Het-Buch/Personal-Intelligence-Platform/checks.yml?branch=work%2Fdesign&label=checks%20on%20work%2Fdesign&labelColor=1B1B1B&logo=githubactions&logoColor=white)](https://github.com/Het-Buch/Personal-Intelligence-Platform/actions/workflows/checks.yml?query=branch%3Awork%2Fdesign)
[![Python 3.14](https://img.shields.io/badge/Python-3.14-FFB42B?labelColor=1B1B1B&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.168-FFB42B?labelColor=1B1B1B&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL 17](https://img.shields.io/badge/PostgreSQL-17-FFB42B?labelColor=1B1B1B&logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![All rights reserved](https://img.shields.io/badge/licence-all%20rights%20reserved-FFB42B?labelColor=1B1B1B&logo=data:image%2Fsvg%2Bxml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNCAyNCI%2BPHBhdGggZmlsbD0ibm9uZSIgc3Ryb2tlPSIjZmZmIiBzdHJva2Utd2lkdGg9IjMiIGQ9Ik03IDExVjdhNSA1IDAgMCAxIDEwIDB2NCIvPjxwYXRoIGZpbGw9IiNmZmYiIGQ9Ik00IDExaDE2djExSDR6Ii8%2BPC9zdmc%2B)](LICENSE)

A private app that runs on my own laptop. It is still being built, and nothing here is ready to use.

The first part is a local foundation: sign-in with a password and an authenticator code, file import with a preview, and background jobs that survive a restart. It uses only made-up data so far.

`main` holds an earlier piece of this. The newest work is on the [`work/design`](https://github.com/Het-Buch/Personal-Intelligence-Platform/tree/work/design) branch.

## Tests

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

Copyright 2026 Het-Buch. All rights reserved. The code is here to read. Ask me before you run, copy, change or share it. The packages it uses keep their own licences. See [LICENSE](LICENSE).
