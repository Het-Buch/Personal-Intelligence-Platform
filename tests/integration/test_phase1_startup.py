import ctypes
import http.client
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time

import pytest


ROOT = Path(__file__).resolve().parents[2]
DB_PORT = 8080
API_PORT = 8000
DATABASE = "pip_phase1_synthetic"
ADMIN = "pip_fixture_admin"
OLDER_BIN = Path(os.environ.get("PIP_OLDER_POSTGRES_BIN", "C:/Program Files/PostgreSQL/17/bin"))
LIBPQ_DIAGNOSTIC = "Psycopg python, libpq 17.12 from .work/phase1-runtime/postgresql-17.12/pgsql/bin/libpq.dll"


def run(*args, env=None, check=True, input_text=None):
    return subprocess.run(
        args, cwd=ROOT, env=env, check=check, input=input_text,
        capture_output=True, text=True, timeout=90,
    )


def assert_port_closed(port):
    listeners = []
    for line in run("netstat.exe", "-ano", "-p", "tcp").stdout.splitlines():
        fields = line.split()
        if len(fields) == 5 and fields[3] == "LISTENING" and fields[1].endswith(f":{port}"):
            listeners.append(line)
    assert not listeners, f"Test port {port} already has a listener."


@pytest.fixture
def cluster(request, tmp_path):
    assert not ctypes.windll.shell32.IsUserAnAdmin(), "Run tests as a standard user."
    binaries = request.param
    password = secrets.token_hex(32)
    api_password = secrets.token_hex(32)
    migration_password = secrets.token_hex(32)
    cluster_path = tmp_path / "data"
    password_file = tmp_path / "password"
    assert_port_closed(DB_PORT)
    try:
        password_file.write_text(password + "\n", encoding="ascii")
        run(
            binaries / "initdb.exe",
            "-D", cluster_path,
            "-U", ADMIN,
            "--auth=scram-sha-256",
            "--encoding=UTF8",
            "--locale=C",
            f"--pwfile={password_file}",
        )
    finally:
        password_file.unlink(missing_ok=True)

    controller = binaries / "pg_ctl.exe"
    assert_port_closed(DB_PORT)
    try:
        postgres_log = tmp_path / "postgres.log"
        started = subprocess.run(
            [controller, "start", "-D", cluster_path, "-w", "-t", "30",
             "-l", postgres_log, "-o", f"-h 127.0.0.1 -p {DB_PORT}"],
            cwd=ROOT, timeout=45, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        assert started.returncode == 0, postgres_log.read_text(encoding="utf-8")
        base_env = {
            key: value for key, value in os.environ.items()
            if not key.upper().startswith("PG")
            and key.upper() not in {"PIP_PHASE1_DB_PASSWORD", "PIP_PHASE1_MIGRATION_PASSWORD"}
        }
        base_env["PIP_PHASE1_DB_PORT"] = str(DB_PORT)
        admin_env = {**base_env, "PGPASSWORD": password}
        api_env = {**base_env, "PIP_PHASE1_DB_PASSWORD": api_password}
        migration_env = {**base_env, "PIP_PHASE1_MIGRATION_PASSWORD": migration_password}
        client = [
            binaries / "psql.exe", "-X", "-w", "-h", "127.0.0.1",
            "-p", str(DB_PORT), "-U", ADMIN, "-d", "postgres",
            "-Atv", "ON_ERROR_STOP=1",
        ]
        run(
            *client,
            input_text=f"""
                CREATE ROLE pip_api LOGIN NOSUPERUSER NOBYPASSRLS PASSWORD '{api_password}';
                CREATE ROLE pip_migrator LOGIN NOSUPERUSER NOBYPASSRLS PASSWORD '{migration_password}';
                CREATE DATABASE {DATABASE} OWNER pip_migrator;
                REVOKE ALL ON DATABASE {DATABASE} FROM PUBLIC;
                GRANT CONNECT ON DATABASE {DATABASE} TO pip_api;
            """,
            env=admin_env,
        )
        version = run(*client, "-c", "SHOW server_version_num", env=admin_env).stdout.strip()
        client[client.index("-d") + 1] = DATABASE
        yield int(version), api_env, migration_env, client, admin_env
    finally:
        if (cluster_path / "postmaster.pid").exists():
            run(controller, "stop", "-D", cluster_path, "-m", "fast", "-w", "-t", "30")
        assert_port_closed(DB_PORT)


@pytest.mark.parametrize(
    "cluster",
    [OLDER_BIN],
    indirect=True,
)
def test_old_server_refused_by_api_and_migrations(cluster):
    version, api_env, migration_env, client, admin_env = cluster
    assert 170000 <= version < 170012, "Provide a pre-17.12 PostgreSQL 17 binary folder."
    assert_port_closed(API_PORT)
    try:
        for arguments, env in (
            (("-m", "app"), api_env),
            (("-m", "alembic", "upgrade", "head"), migration_env),
        ):
            result = run(sys.executable, *arguments, env=env, check=False)
            assert result.returncode != 0, result.stdout
            assert "PostgreSQL 17.12 or newer" in result.stderr, result.stderr
            assert str(version) in result.stderr
    finally:
        assert_port_closed(API_PORT)
    tables = run(
        *client, "-c", "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'",
        env=admin_env,
    )
    assert tables.stdout.strip() == "0"
    print(f"API and Alembic refused server {version}. No migration tables were created.")


@pytest.mark.parametrize(
    "cluster", [ROOT / ".work/phase1-runtime/postgresql-17.12/pgsql/bin"], indirect=True
)
def test_patched_server_backs_api_and_migration(cluster, tmp_path):
    version, api_env, migration_env, client, admin_env = cluster
    assert version == 170012
    for env in (api_env, migration_env):
        env["PATH"] = str(OLDER_BIN) + os.pathsep + env["PATH"]
    assert_port_closed(API_PORT)
    app_log = tmp_path / "api.log"
    with app_log.open("w", encoding="utf-8") as log:
        process = subprocess.Popen(
            [sys.executable, "-m", "app"], cwd=ROOT, env=api_env, stdout=log, stderr=log
        )
        try:
            deadline = time.monotonic() + 15
            while True:
                client_http = http.client.HTTPConnection("127.0.0.1", API_PORT, timeout=2)
                try:
                    client_http.request("GET", "/v1/health")
                    response = client_http.getresponse()
                    assert response.status == 200 and b'"status":"ok"' in response.read()
                    client_http.request("GET", "/v1/health", headers={"Host": "example.invalid"})
                    assert client_http.getresponse().status == 400
                    break
                except (ConnectionRefusedError, TimeoutError):
                    if process.poll() is not None or time.monotonic() >= deadline:
                        pytest.fail(app_log.read_text(encoding="utf-8"))
                    time.sleep(0.1)
                finally:
                    client_http.close()
        finally:
            process.terminate()
            process.wait(timeout=15)
            assert_port_closed(API_PORT)
    assert LIBPQ_DIAGNOSTIC in app_log.read_text(encoding="utf-8")

    can_create = run(
        *client, "-c", "SELECT has_schema_privilege('pip_api', 'public', 'CREATE')",
        env=admin_env,
    )
    assert can_create.stdout.strip() == "f"
    for privilege in ("SUPERUSER", "BYPASSRLS"):
        run(*client, "-c", f"ALTER ROLE pip_api {privilege}", env=admin_env)
        try:
            rejected = run(sys.executable, "-m", "app", env=api_env, check=False)
            assert rejected.returncode != 0
            assert "SUPERUSER or BYPASSRLS" in rejected.stderr, rejected.stderr
        finally:
            run(*client, "-c", f"ALTER ROLE pip_api NO{privilege}", env=admin_env)
            assert_port_closed(API_PORT)

    versions = tmp_path / "versions"
    versions.mkdir()
    (versions / "phase1_probe.py").write_text(
        'from alembic import op\n'
        'revision = "phase1_probe"\n'
        'down_revision = None\n'
        'def upgrade():\n'
        '    op.execute("CREATE TABLE phase1_probe (id integer)")\n',
        encoding="ascii",
    )
    script = (
        "import sys; from alembic import command; from alembic.config import Config; "
        "config = Config('alembic.ini'); "
        "config.set_main_option('version_locations', sys.argv[1]); command.upgrade(config, 'head')"
    )
    migration = run(sys.executable, "-c", script, str(versions), env=migration_env)
    assert LIBPQ_DIAGNOSTIC in migration.stderr
    table = run(
        *client, "-c", "SELECT to_regclass('public.phase1_probe')",
        env=admin_env,
    )
    assert table.stdout.strip() == "phase1_probe"
    print(f"API and Alembic used {LIBPQ_DIAGNOSTIC}.")
