import ctypes
from contextlib import contextmanager
import http.client
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time

import pytest


ROOT = Path(__file__).resolve().parents[2]
DB_PORT = int(os.environ.get("PIP_PHASE1_DB_PORT", "8080"))
API_PORT = 8000
DATABASE = "pip_phase1_synthetic"
ADMIN = "pip_fixture_admin"
OLDER_BIN = Path(os.environ.get("PIP_OLDER_POSTGRES_BIN", "C:/Program Files/PostgreSQL/17/bin"))
PATCHED_BIN = ROOT / ".work/phase1-runtime/postgresql-17.12/pgsql/bin"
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


def health(host=None):
    headers = {"Host": host} if host else {}
    client_http = http.client.HTTPConnection("127.0.0.1", API_PORT, timeout=8)
    try:
        client_http.request("GET", "/v1/health", headers=headers)
        response = client_http.getresponse()
        if response.status in (200, 503):
            assert response.getheader("Cache-Control") == "no-store"
        return response.status, response.read()
    finally:
        client_http.close()


@contextmanager
def running_api(env, tmp_path):
    assert_port_closed(API_PORT)
    app_log = tmp_path / "api.log"
    with app_log.open("w", encoding="utf-8") as log:
        process = subprocess.Popen(
            [sys.executable, "-m", "app"], cwd=ROOT, env=env, stdout=log, stderr=log
        )
        try:
            deadline = time.monotonic() + 25
            while True:
                try:
                    assert health() == (200, b'{"status":"ok"}')
                    break
                except (ConnectionRefusedError, TimeoutError):
                    if process.poll() is not None or time.monotonic() >= deadline:
                        pytest.fail(app_log.read_text(encoding="utf-8"))
                    time.sleep(0.1)
            yield
        finally:
            process.terminate()
            process.wait(timeout=15)
            assert_port_closed(API_PORT)
    assert LIBPQ_DIAGNOSTIC in app_log.read_text(encoding="utf-8")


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
                CREATE ROLE pip_schema_owner NOLOGIN;
                GRANT pip_schema_owner TO pip_migrator WITH INHERIT FALSE, SET TRUE;
                CREATE DATABASE {DATABASE} OWNER pip_schema_owner TEMPLATE template0
                    LOCALE_PROVIDER icu ICU_LOCALE 'tr-TR';
                REVOKE ALL ON DATABASE {DATABASE} FROM PUBLIC;
                GRANT CONNECT ON DATABASE {DATABASE} TO pip_api, pip_migrator;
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
    "cluster", [PATCHED_BIN], indirect=True
)
def test_patched_server_backs_api_and_migration(cluster, tmp_path):
    version, api_env, migration_env, client, admin_env = cluster
    assert version == 170012
    for env in (api_env, migration_env):
        env["PATH"] = str(OLDER_BIN) + os.pathsep + env["PATH"]
    with running_api(api_env, tmp_path):
        assert health("example.invalid")[0] == 400

    can_create = run(
        *client, "-c", "SELECT has_schema_privilege('pip_api', 'public', 'CREATE')",
        env=admin_env,
    )
    assert can_create.stdout.strip() == "f"
    run(
        *client, input_text="""
            CREATE ROLE pip_fixture_bypass NOLOGIN BYPASSRLS;
            CREATE ROLE pip_fixture_group NOLOGIN;
            GRANT pip_fixture_bypass TO pip_fixture_group;
        """, env=admin_env,
    )
    cases = [
        (f"ALTER ROLE pip_api {flag}", f"ALTER ROLE pip_api NO{flag}")
        for flag in ("SUPERUSER", "BYPASSRLS", "CREATEROLE", "REPLICATION", "CREATEDB")
    ] + [
        (f"GRANT {role} TO pip_api", f"REVOKE {role} FROM pip_api")
        for role in ("pip_migrator", "pip_schema_owner", "pip_fixture_group", "pg_execute_server_program")
    ]
    cases.append((
        "GRANT pip_migrator TO pip_api WITH INHERIT FALSE, SET FALSE",
        "REVOKE pip_migrator FROM pip_api",
    ))
    cases.append(("ALTER ROLE pip_schema_owner LOGIN", "ALTER ROLE pip_schema_owner NOLOGIN"))
    startup = (
        "import asyncio\n"
        "from app.__main__ import app, lifespan\n"
        "async def verify():\n    async with lifespan(app):\n        pass\n"
        "asyncio.run(verify())"
    )
    for grant, revoke in cases:
        run(*client, "-c", grant, env=admin_env)
        try:
            rejected = run(sys.executable, "-c", startup, env=api_env, check=False)
            assert rejected.returncode != 0, grant
            assert "restricted role" in rejected.stderr, rejected.stderr
        finally:
            run(*client, "-c", revoke, env=admin_env)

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


@pytest.mark.parametrize("cluster", [PATCHED_BIN], indirect=True)
def test_health_refuses_requests_after_postgres_stops(cluster, tmp_path):
    _, api_env, _, _, _ = cluster
    with running_api(api_env, tmp_path):
        run(PATCHED_BIN / "pg_ctl.exe", "stop", "-D", tmp_path / "data", "-m", "fast", "-w")
        assert_port_closed(DB_PORT)
        assert health() == (503, b'{"status":"unavailable"}')


@pytest.mark.parametrize("cluster", [PATCHED_BIN], indirect=True)
def test_identity_parent_migration(cluster):
    _, api_env, migration_env, client, admin_env = cluster
    run(sys.executable, "-m", "alembic", "upgrade", "0001_identity_parents", env=migration_env)

    def sql(statement, *, check=True):
        return run(*client, "-v", "VERBOSITY=verbose", "-c", statement, env=admin_env, check=check)

    names = sql(
        "SELECT tablename, tableowner FROM pg_catalog.pg_tables "
        "WHERE schemaname = 'identity' ORDER BY tablename"
    )
    assert names.stdout.splitlines() == ["account|pip_schema_owner", "workspace|pip_schema_owner"]
    others = sql("""
        SELECT pg_get_userbyid(nspowner) FROM pg_namespace WHERE nspname = 'identity'
        UNION ALL SELECT pg_get_userbyid(proowner) FROM pg_proc WHERE pronamespace = 'identity'::regnamespace
        UNION ALL SELECT rolcanlogin::text FROM pg_roles WHERE rolname = 'pip_schema_owner'
    """)
    assert others.stdout.splitlines() == ["pip_schema_owner", "pip_schema_owner", "false"]
    assert sql("SELECT count(*) FROM identity.account").stdout.strip() == "0"

    first = "00000000-0000-4000-8000-000000000001"
    second = "00000000-0000-4000-8000-000000000002"
    workspace = "00000000-0000-4000-8000-000000000011"
    # Made by the approved library from random text. The form matters here, not the password.
    good_hash = "$argon2id$v=19$m=65536,t=3,p=1$bQHtEPEqGMHjJiQyFW2GTw$ztEcMhKqwWt2xjNeylbX1Kd/VogrWKrkG+lOLSX7YYQ"
    sql(f"""
        INSERT INTO identity.account (id, login, password_hash, state)
        VALUES ('{first}', 'owner-iris@example.invalid', '{good_hash}', 'active'),
               ('{second}', 'owner-two@example.invalid', '{good_hash}', 'active');
        INSERT INTO identity.workspace (id, owner_id, name, state, finance_home)
        VALUES ('{workspace}', '{first}', 'First home', 'active', true),
               (gen_random_uuid(), '{second}', 'Second home', 'active', true);
    """)

    add_account = (
        "INSERT INTO identity.account (id, login, password_hash, state) "
        "VALUES (gen_random_uuid(), {}, '{}', 'active')"
    )
    for statement, sqlstate in (
        (add_account.format("'owner-iris@example.invalid'", good_hash), "23505"),
        (add_account.format("'OWNER-IRIS@example.invalid'", good_hash), "23514"),
        (add_account.format("'owner-three@example.invalid'", "$argon2id$fixture"), "23514"),
        (add_account.format("'owner-three@example.invalid'", good_hash[:-1]), "23514"),
        (add_account.format("'owner-three@example.invalid'", good_hash + "A"), "23514"),
        (add_account.format("'owner-three@example.invalid'", good_hash.replace("argon2id", "argon2i")), "23514"),
        (add_account.format("'owner-three@example.invalid'", "a plain password"), "23514"),
        (add_account.format("E'owner-iris@example.invalid\\t'", good_hash), "23514"),
        (add_account.format("U&'owner\\00A0iris@example.invalid'", good_hash), "23514"),
        (add_account.format("U&'\\043Ewner-iris@example.invalid'", good_hash), "23514"),
        (
            "INSERT INTO identity.workspace (id, owner_id, name, state, finance_home) VALUES "
            f"(gen_random_uuid(), '{first}', 'Extra home', 'active', true)",
            "23505",
        ),
        (
            "INSERT INTO identity.workspace (id, owner_id, name, state) VALUES "
            "(gen_random_uuid(), gen_random_uuid(), 'Unknown owner', 'active')",
            "23503",
        ),
        (f"UPDATE identity.workspace SET owner_id = '{second}', finance_home = false WHERE id = '{workspace}'", "23514"),
        (f"UPDATE identity.account SET credential_generation = 0 WHERE id = '{first}'", "23514"),
    ):
        result = sql(statement, check=False)
        assert result.returncode != 0 and sqlstate in result.stderr, result.stderr

    assert sql(f"SELECT owner_id FROM identity.workspace WHERE id = '{workspace}'").stdout.strip() == first
    assert sql("SELECT count(*) FROM identity.workspace").stdout.strip() == "2"

    privileges = sql("""
        SELECT has_schema_privilege('pip_api', 'identity', 'USAGE'),
               has_table_privilege('pip_api', 'identity.account', 'SELECT, INSERT, UPDATE, DELETE'),
               has_table_privilege('pip_api', 'identity.workspace', 'SELECT, INSERT, UPDATE, DELETE')
    """)
    assert privileges.stdout.strip() == "f|f|f"

    def query_as(role, password, *statements):
        login = ["-U", role, *(part for text in statements for part in ("-c", text))]
        return run(*client, "-q", "-v", "VERBOSITY=verbose", *login,
                   env={**admin_env, "PGPASSWORD": password}, check=False)

    api = ("pip_api", api_env["PIP_PHASE1_DB_PASSWORD"])
    migrator = ("pip_migrator", migration_env["PIP_PHASE1_MIGRATION_PASSWORD"])
    for table in ("account", "workspace"):
        query = f"SELECT count(*) FROM identity.{table}"
        for login in (api, migrator):
            denied = query_as(*login, query)
            assert denied.returncode != 0 and "42501" in denied.stderr, denied.stderr
        hidden = query_as(*migrator, "SET ROLE pip_schema_owner", query)
        assert hidden.returncode == 0 and hidden.stdout.strip() == "0", hidden.stderr

    undo = run(sys.executable, "-m", "alembic", "downgrade", "base", env=migration_env, check=False)
    assert undo.returncode != 0 and "has no attribute 'downgrade'" in undo.stderr, undo.stderr
    assert sql("SELECT count(*) FROM identity.account").stdout.strip() == "2"

    # The first published form of this revision left the tables with the migration login.
    run(sys.executable, "-m", "alembic", "upgrade", "head", env=migration_env)
    for table in ("public.alembic_version", "identity.account"):
        sql(f"ALTER TABLE {table} OWNER TO pip_migrator")
        stale = run(sys.executable, "-m", "alembic", "upgrade", "head", env=migration_env, check=False)
        assert stale.returncode != 0 and "Recreate the synthetic database" in stale.stderr, stale.stderr
        sql(f"ALTER TABLE {table} OWNER TO pip_schema_owner")
