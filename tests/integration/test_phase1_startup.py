from base64 import b32encode
from concurrent.futures import ThreadPoolExecutor
import ctypes
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from hashlib import sha256
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
from threading import Barrier
import time
from uuid import uuid4

from argon2 import PasswordHasher
import pytest
from sqlalchemy.exc import DBAPIError

from app import credentials, journal, secret_store, setup
from app.database import DatabasePolicyError, FIXED_ROLES, ROLE_SCRIPT, SETUP_ROLE, create_database_engine
from app.sign_in import SESSION


ROOT = Path(__file__).resolve().parents[2]
DB_PORT = int(os.environ.get("PIP_PHASE1_DB_PORT", "8080"))
API_PORT = 8000
DATABASE = "pip_phase1_synthetic"
ADMIN = "pip_fixture_admin"
OLDER_BIN = Path(os.environ.get("PIP_OLDER_POSTGRES_BIN", ROOT / ".work/phase1-runtime/postgresql-17.9/pgsql/bin"))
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


def uid(number):
    return f"'00000000-0000-4000-8000-{number:012}'"


def insert(table, **values):
    return f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join(map(str, values.values()))})"


def assert_refused(client, env, refusals):
    """One client runs them all. Each prints the error code of its last statement."""
    script = "".join(
        f"BEGIN;\n{statement};\n\\echo code :SQLSTATE\nROLLBACK;\n" for statement, _ in refusals
    )
    tried = run(*client, "-q", input_text="\\set ON_ERROR_STOP off\n" + script, env=env)
    codes = [line.removeprefix("code ") for line in tried.stdout.splitlines() if line.startswith("code ")]
    assert list(zip(codes, refusals, strict=True)) == [(code, (text, code)) for text, code in refusals], tried.stderr


def wait_for(sql, state, seconds=10):
    deadline = time.monotonic() + seconds
    while sql(f"SELECT count(*) FROM pg_stat_activity WHERE {state}").stdout.strip() != "1":
        assert time.monotonic() < deadline, f"No client reached: {state}"


@contextmanager
def held(client, env, sql, statement):
    """Leave the statement in an open transaction, then roll it back."""
    with subprocess.Popen([*client, "-q"], cwd=ROOT, env=env, text=True, stdin=subprocess.PIPE,
                          stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) as holder:
        holder.stdin.write(f"BEGIN;\n{statement};\n")
        holder.stdin.flush()
        wait_for(sql, "state = 'idle in transaction' AND backend_xid IS NOT NULL")
        yield holder
        holder.stdin.close()


@pytest.fixture
def cluster(request, tmp_path):
    assert not ctypes.windll.shell32.IsUserAnAdmin(), "Run tests as a standard user."
    binaries = request.param
    password = secrets.token_hex(32)
    api_password = secrets.token_hex(32)
    migration_password = secrets.token_hex(32)
    sign_in_password = secrets.token_hex(32)
    worker_password = secrets.token_hex(32)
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
        base_env["PIP_LOCAL_FOLDER"] = str(tmp_path)
        admin_env = {**base_env, "PGPASSWORD": password}
        api_env = {**base_env, "PIP_PHASE1_DB_PASSWORD": api_password, "PIP_PHASE1_SIGN_IN_PASSWORD": sign_in_password,
                   "PIP_PHASE1_WORKER_PASSWORD": worker_password}
        migration_env = {**base_env, "PIP_PHASE1_MIGRATION_PASSWORD": migration_password}
        client = [
            binaries / "psql.exe", "-X", "-w", "-h", "127.0.0.1",
            "-p", str(DB_PORT), "-U", ADMIN, "-d", "postgres",
            "-Atv", "ON_ERROR_STOP=1",
        ]
        run(
            *client,
            input_text=f"""
                {ROLE_SCRIPT}
                ALTER ROLE pip_api LOGIN PASSWORD '{api_password}';
                ALTER ROLE pip_sign_in LOGIN PASSWORD '{sign_in_password}';
                ALTER ROLE pip_worker LOGIN PASSWORD '{worker_password}';
                ALTER ROLE pip_setup LOGIN;
                ALTER ROLE pip_migrator LOGIN PASSWORD '{migration_password}';
                CREATE DATABASE {DATABASE} OWNER pip_schema_owner TEMPLATE template0
                    LOCALE_PROVIDER icu ICU_LOCALE 'tr-TR';
                REVOKE ALL ON DATABASE {DATABASE} FROM PUBLIC;
                GRANT CONNECT ON DATABASE {DATABASE} TO pip_api, pip_sign_in, pip_worker, pip_setup, pip_migrator,
                    pip_backup;
            """,
            env=admin_env,
        )
        version = run(*client, "-c", "SHOW server_version_num", env=admin_env).stdout.strip()
        client[client.index("-d") + 1] = DATABASE
        yield int(version), api_env, migration_env, client, admin_env
    finally:
        if (cluster_path / "postmaster.pid").exists():
            # The files are thrown away, so nothing waits for a slow disk to save them.
            run(controller, "stop", "-D", cluster_path, "-m", "immediate", "-w", "-t", "60")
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
def test_patched_server_backs_api_and_migration(cluster, tmp_path, monkeypatch):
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
    for role in FIXED_ROLES:
        cases += [
            (f"ALTER ROLE {role} {flag}", f"ALTER ROLE {role} NO{flag}")
            for flag in ("LOGIN", "SUPERUSER", "BYPASSRLS", "CREATEROLE")
        ]
        cases.append((f"GRANT pg_read_all_data TO {role}", f"REVOKE pg_read_all_data FROM {role}"))
    startup = (
        "import asyncio\n"
        "from app.__main__ import app, lifespan\n"
        "async def verify():\n    async with lifespan(app):\n        pass\n"
        "asyncio.run(verify())"
    )
    # The first case starts the program. The others call the same check, which is much quicker.
    for name in ("PIP_PHASE1_DB_PASSWORD", "PIP_PHASE1_DB_PORT"):
        monkeypatch.setenv(name, api_env[name])
    create_database_engine().connect().close()
    for number, (grant, revoke) in enumerate(cases):
        run(*client, "-c", grant, env=admin_env)
        try:
            if number == 0:
                rejected = run(sys.executable, "-c", startup, env=api_env, check=False)
                assert rejected.returncode != 0 and "restricted role" in rejected.stderr, rejected.stderr
            else:
                with pytest.raises(DatabasePolicyError, match="restricted role"):
                    create_database_engine().connect()
        finally:
            run(*client, "-c", revoke, env=admin_env)

    # A kept connection is used again, is checked before every use, and is replaced when the server has ended it.
    kept = create_database_engine(keep=1)

    def server_process():
        with kept.connect() as connection:
            return connection.exec_driver_sql("SELECT pg_backend_pid()").scalar_one()

    first = server_process()
    assert server_process() == first
    grant, revoke = cases[-1]
    run(*client, "-c", grant, env=admin_env)
    with pytest.raises(DatabasePolicyError, match="restricted role"):
        kept.connect()
    run(*client, "-c", revoke, env=admin_env)
    second = server_process()
    run(*client, "-c", f"SELECT pg_terminate_backend({second}, 5000)", env=admin_env)
    assert len({first, second, server_process()}) == 3
    kept.dispose()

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
        run(PATCHED_BIN / "pg_ctl.exe", "stop", "-D", tmp_path / "data", "-m", "immediate", "-w")
        assert_port_closed(DB_PORT)
        assert health() == (503, b'{"status":"unavailable"}')
        # The running program names the request, the error and its own line in its file, and not what was sent.
        sent = "x" * 43
        asking = http.client.HTTPConnection("127.0.0.1", API_PORT, timeout=40)
        asking.request("GET", "/v1/session", headers={"Cookie": f"{SESSION}={sent}"})
        answer = asking.getresponse()
        number = json.loads(answer.read())["request_id"]
        asking.close()
        kept = (tmp_path / "logs" / "app.log").read_text(encoding="utf-8")
        assert answer.status == 503 and sent not in kept
        assert re.search(rf"Request {number} failed: \w+ at app/\w+[.]py:\d+[.]", kept), kept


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


@pytest.mark.parametrize("cluster", [PATCHED_BIN], indirect=True)
def test_identity_sign_in_and_permission_tables(cluster):
    _, _, migration_env, client, admin_env = cluster
    run(sys.executable, "-m", "alembic", "upgrade", "head", env=migration_env)

    def sql(statement, *, check=True):
        return run(*client, "-v", "VERBOSITY=verbose", "-c", statement, env=admin_env, check=check)

    one, two, home, side, other = (uid(number) for number in (1, 2, 11, 12, 21))
    member, side_member, other_member = uid(31), uid(32), uid(33)
    old, current, late = uid(51), uid(52), uid(53)
    good_hash = "'$argon2id$v=19$m=65536,t=3,p=1$bQHtEPEqGMHjJiQyFW2GTw$ztEcMhKqwWt2xjNeylbX1Kd/VogrWKrkG+lOLSX7YYQ'"
    digest = "sha256(gen_random_uuid()::text::bytea)"

    def scoped(table, owner=one, workspace=home, **values):
        return insert(table, id="gen_random_uuid()", owner_id=owner, workspace_id=workspace, **values)

    def membership(**values):
        return insert("identity.membership", **{
            "id": "gen_random_uuid()", "owner_id": one, "workspace_id": home,
            "principal_id": one, "role": "'owner'", "state": "'active'", **values,
        })

    def factor(**values):
        return insert("identity.factor", id="gen_random_uuid()", account_id=one, **values)

    def challenge(**values):
        return insert("identity.challenge", **{
            "id": "gen_random_uuid()", "account_id": one, "token_hash": digest, "pre_session_hash": digest,
            "purpose": "'sign_in'", "expires_at": "now() + interval '5 minutes'", **values,
        })

    def session(**values):
        return insert("identity.session", **{
            "id": "gen_random_uuid()", "account_id": one, "membership_id": member, "token_hash": digest,
            "auth_level": 2, "generation": 1, "password_verified_at": "now()", "code_verified_at": "now()",
            "seen_at": "now()", "expires_at": "now() + interval '12 hours'", **values,
        })

    def grant(**values):
        return scoped('policy."grant"', **{
            "purpose": "'daily_prices'", "target_kind": "'ingest.source'", "target_ref": uid(41),
            "valid_from": "now()", **values,
        })

    sql(";".join([
        insert("identity.account", id=one, login="'owner-iris@example.invalid'", password_hash=good_hash, state="'active'"),
        insert("identity.account", id=two, login="'owner-two@example.invalid'", password_hash=good_hash, state="'active'"),
        insert("identity.workspace", id=home, owner_id=one, name="'Home'", state="'active'", finance_home="true"),
        insert("identity.workspace", id=side, owner_id=one, name="'Side'", state="'active'"),
        insert("identity.workspace", id=other, owner_id=two, name="'Other'", state="'active'", finance_home="true"),
        membership(id=member),
        membership(id=side_member, workspace_id=side),
        f"UPDATE identity.membership SET state = 'revoked', revoked_at = now() WHERE id = {side_member}",
        membership(id=other_member, owner_id=two, workspace_id=other, principal_id=two),
        scoped("identity.owner_setting"),
        factor(kind="'totp'", secret_ref="gen_random_uuid()", last_step=5),
        factor(kind="'recovery_code'", recovery_hash=good_hash),
        "UPDATE identity.factor SET used_at = now() WHERE kind = 'recovery_code'",
        factor(kind="'recovery_code'", recovery_hash=good_hash),
        challenge(),
        "UPDATE identity.challenge SET tries = 4",
        session(id=current),
        # Signed in 11 hours ago. Only a fixture may switch the triggers off to write an old row.
        "SET LOCAL session_replication_role = replica",
        session(id=old, created_at="now() - interval '11 hours'", expires_at="now() + interval '1 hour'",
                password_verified_at="now() - interval '11 hours'", code_verified_at="now() - interval '11 hours'"),
        "SET LOCAL session_replication_role = origin",
        scoped("policy.control"),
        grant(principal_id=one),
        grant(principal_id=one, revision=2),
        grant(service_key="'price_reader'"),
    ]))
    defaults = sql("""
        SELECT stock_cap_inr, reserve_months, cash_expiry_days, ipo_cap_inr IS NULL AND ipo_lot_cap IS NULL,
               time_zone, expense_policy_confirmed OR ipo_policy_confirmed, revision FROM identity.owner_setting
    """)
    assert defaults.stdout.strip() == "3000.00|3|35|t|Asia/Kolkata|f|1"
    control = sql("SELECT stopped, kill_generation, privacy_generation, authority_generation FROM policy.control")
    assert control.stdout.strip() == "t|1|1|1"

    def change(table, values):
        return f"UPDATE {table} SET {values}"

    def rotation(**values):
        carried = {name: f"(SELECT {name} FROM identity.session WHERE id = {old})"
                   for name in ("password_verified_at", "code_verified_at", "expires_at")}
        return session(**{"prior_id": old, **carried, **values})

    revoke = "state = 'revoked', revoked_at = now()"
    revoke_member = change("identity.membership", f"{revoke} WHERE id = {member}")
    later = "created_at = created_at + interval '1 hour', expires_at = expires_at + interval '1 hour'"
    setting = "identity.owner_setting"
    check, unique, missing = "23514", "23505", "23503"
    refusals = (
        (membership(), unique),
        (membership(owner_id=two, workspace_id=other), check),
        (membership(owner_id=two, workspace_id=home, principal_id=two), missing),
        (membership(owner_id=two, workspace_id=other, principal_id=two, role="'guest'"), check),
        (change("identity.membership", "state = 'revoked'"), check),
        (change("identity.membership", "revoked_at = now() WHERE state = 'active'"), check),
        (scoped(setting, workspace=side), unique),
        (f"DELETE FROM {setting}; " + scoped(setting, workspace=side), missing),
        (f"DELETE FROM {setting}; " + scoped(setting, workspace=side, finance_home="false"), check),
        (change("identity.workspace", f"finance_home = false WHERE id = {home}"), missing),
        *((change(setting, values), check) for values in (
            "stock_cap_inr = 3000.01", "stock_cap_inr = 0", "stock_cap_inr = 'NaN'",
            "ipo_cap_inr = 0", "ipo_cap_inr = 'NaN'", "ipo_lot_cap = 0", "ipo_lot_cap = 2", "reserve_months = -1",
            "cash_expiry_days = 0", "time_zone = ' '", "revision = 0",
        )),
        (factor(kind="'totp'", secret_ref="gen_random_uuid()", last_step=6), unique),
        (factor(kind="'totp'", secret_ref="gen_random_uuid()"), check),
        (factor(kind="'totp'", last_step=6), check),
        (factor(kind="'totp'", secret_ref="gen_random_uuid()", last_step=6, recovery_hash=good_hash), check),
        (change("identity.factor", "used_at = now() WHERE kind = 'totp'"), check),
        (factor(kind="'recovery_code'"), check),
        (factor(kind="'recovery_code'", recovery_hash="'A plain code'"), check),
        (factor(kind="'recovery_code'", recovery_hash=good_hash, last_step=1), check),
        (factor(kind="'recovery_code'", recovery_hash=good_hash, secret_ref="gen_random_uuid()"), check),
        (factor(kind="'sms'", secret_ref="gen_random_uuid()", last_step=1), check),
        (change("identity.challenge", "tries = 6"), check),
        # A record starts unused. Only a later change can end it.
        (challenge(tries=1), check),
        (challenge(consumed_at="now() + interval '1 minute'"), check),
        (session(revoked_at="now()"), check),
        (f"DELETE FROM identity.membership WHERE id = {side_member}; "
         + membership(workspace_id=side, state="'revoked'", revoked_at="now()"), check),
        *((factor(kind="'recovery_code'", recovery_hash=good_hash, **{name: "now()"}), check)
          for name in ("used_at", "revoked_at")),
        (challenge(purpose="'reset'"), check),
        (challenge(token_hash="'\\x00'"), check),
        (challenge(pre_session_hash=f"substr({digest}, 1, 31)"), check),
        (challenge(expires_at="now() + interval '310 seconds'"), check),
        (challenge(expires_at="now()"), check),
        (challenge(token_hash="(SELECT token_hash FROM identity.challenge)"), unique),
        *((change("identity.challenge", values), check) for values in (
            later, "expires_at = expires_at - interval '1 second'", "purpose = 'step_up'", "tries = 3",
            f"token_hash = {digest}", f"account_id = {two}",
        )),
        (change("identity.challenge", "consumed_at = now()") + "; "
         + change("identity.challenge", "consumed_at = NULL"), check),
        (challenge(created_at="now() + interval '1 hour'", expires_at="now() + interval '65 minutes'"), check),
        (session(membership_id=other_member), missing),
        (session(token_hash=f"substr({digest}, 1, 31)"), check),
        (session(auth_level=1), check),
        (session(generation=0), check),
        (session(expires_at="now() + interval '43210 seconds'"), check),
        (session(expires_at="now()"), check),
        (session(token_hash="(SELECT token_hash FROM identity.session LIMIT 1)"), unique),
        *((change("identity.session", f"{values} WHERE id = {current}"), check) for values in (
            later, "expires_at = expires_at - interval '1 second'", f"membership_id = {side_member}",
            "password_verified_at = now()", "code_verified_at = 'infinity'", "generation = 2", f"token_hash = {digest}",
            f"prior_id = {old}", "seen_at = 'infinity'", "seen_at = '-infinity'", "seen_at = now() + interval '1 minute'",
            "seen_at = seen_at - interval '1 second'", "revoked_at = 'infinity'",
        )),
        (change("identity.session", "revoked_at = now()") + "; " + change("identity.session", "revoked_at = NULL"), check),
        (session(created_at="now() + interval '1 hour'", expires_at="now() + interval '13 hours'"), check),
        *((session(**{name: value}), check) for name in ("password_verified_at", "code_verified_at")
          for value in ("'infinity'", "'-infinity'", "now() + interval '10 seconds'", "now() - interval '310 seconds'")),
        *((rotation(**{name: value}), check) for name in ("password_verified_at", "code_verified_at")
          for value in ("'infinity'", "'-infinity'", "now() + interval '10 seconds'")),
        (rotation(expires_at="now() + interval '12 hours'"), missing),
        (rotation(account_id=two, membership_id=other_member), missing),
        (rotation() + "; " + rotation(), unique),
        # A slow transaction cannot outlive a deadline, although now() still shows its start.
        (challenge(id=late, expires_at="now() + interval '1 second'") + "; SELECT pg_sleep(1.1); "
         + change("identity.challenge", f"consumed_at = now() WHERE id = {late}"), check),
        (session(id=late, expires_at="now() + interval '1 second'") + "; SELECT pg_sleep(1.1); "
         + session(prior_id=late, expires_at=f"(SELECT expires_at FROM identity.session WHERE id = {late})"), check),
        ("SELECT pg_sleep(1.1); " + session(password_verified_at="now() - interval '299 seconds'"), check),
        # The membership keeps its place, and it cannot end while a session still depends on it.
        *((change("identity.membership", f"{values} WHERE id = {member}"), check) for values in (
            f"workspace_id = {side}", f"owner_id = {two}", f"principal_id = {two}", "id = gen_random_uuid()",
            "state = 'revoked', revoked_at = 'infinity'",
        )),
        (revoke_member, missing),
        # The same holds for a role that row security applies to.
        ("CREATE POLICY probe ON identity.membership TO pip_schema_owner USING (true); "
         "SET LOCAL ROLE pip_schema_owner; " + revoke_member, missing),
        (session(membership_id=side_member), missing),
        (change("identity.factor", "last_step = 4 WHERE kind = 'totp'"), check),
        (change("identity.factor", "used_at = NULL WHERE used_at IS NOT NULL"), check),
        (change("identity.factor", f"recovery_hash = {good_hash.replace('ztEc', 'ztEd')} WHERE kind = 'recovery_code'"), check),
        (change("identity.factor", "revoked_at = 'infinity'"), check),
        (change("identity.factor", "revoked_at = now()") + "; " + change("identity.factor", "revoked_at = NULL"), check),
        (scoped("policy.control"), unique),
        *((scoped("policy.control", workspace=side, **{name: 0}), check)
          for name in ("kill_generation", "privacy_generation", "authority_generation", "revision")),
        *((change("policy.control", f"{name} = 9") + "; " + change("policy.control", f"{name} = 8"), check)
          for name in ("kill_generation", "privacy_generation", "authority_generation")),
        # The table check allows 8 here, so only the trigger can refuse it.
        (change("policy.control", "authority_generation = 9, personal_generation = 9") + "; "
         + change("policy.control", "personal_generation = 8"), check),
        (grant(principal_id=one), unique),
        (grant(service_key="'price_reader'"), unique),
        (grant(), check),
        (grant(principal_id=one, service_key="'price_reader'", revision=3), check),
        (grant(service_key="'Price reader'"), check),
        (grant(principal_id=one, revision=3, purpose="''"), check),
        (grant(principal_id=one, revision=3, target_kind="'a b'"), check),
        (grant(principal_id=one, revision=3, expires_at="now()"), check),
    )
    assert_refused(client, admin_env, refusals)

    # Issuing a session and revoking its membership wait for each other.
    issue_other = session(account_id=two, membership_id=other_member)
    revoke_other = change("identity.membership", f"{revoke} WHERE id = {other_member}")
    for first, second in ((issue_other, revoke_other), (revoke_other, issue_other)):
        with held(client, admin_env, sql, first):
            blocked = sql(f"SET lock_timeout = '300ms'; {second}", check=False)
        assert blocked.returncode != 0 and "55P03" in blocked.stderr, blocked.stderr

    # A client that starts in time but waits for the row until after the deadline is refused.
    sql(challenge(id=late, expires_at="now() + interval '3 seconds'"))
    consume = change("identity.challenge", f"consumed_at = now() WHERE id = {late}")
    with held(client, admin_env, sql, f"SELECT FROM identity.challenge WHERE id = {late} FOR UPDATE"):
        waiting = subprocess.Popen([*client, "-v", "VERBOSITY=verbose", "-c", consume], cwd=ROOT, env=admin_env,
                                   text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        wait_for(sql, "wait_event_type = 'Lock'")
        assert sql(f"SELECT expires_at > now() FROM identity.challenge WHERE id = {late}").stdout.strip() == "t"
        time.sleep(3)
    _, refused = waiting.communicate(timeout=20)
    assert waiting.returncode != 0 and "challenge_check1" in refused, refused
    sql(f"DELETE FROM identity.challenge WHERE id = {late}")

    # Forward moves still work, and nothing above left a change behind.
    sql(change(setting, "ipo_lot_cap = 1") + "; " + change(setting, "ipo_lot_cap = NULL"))
    sql(change("identity.challenge", "tries = 5, consumed_at = 'infinity'"))
    # The database replaces the time that the caller sent.
    stamped = sql("SELECT consumed_at BETWEEN created_at AND clock_timestamp() FROM identity.challenge")
    assert stamped.stdout.strip() == "t"
    sql(change("identity.factor", "last_step = 6 WHERE kind = 'totp'"))
    sql(change("identity.session", f"seen_at = GREATEST(seen_at, now()) WHERE id = {current}"))
    sql(rotation())
    # Reactivating a membership does not bring its sessions back.
    sql(change("identity.session", f"revoked_at = now() WHERE membership_id = {member}") + "; " + revoke_member)
    sql(change("identity.membership", f"state = 'active', revoked_at = NULL WHERE id = {member}"))
    assert sql("SELECT count(*) FROM identity.session WHERE revoked_at IS NULL").stdout.strip() == "0"
    undone = sql(change("identity.session", "revoked_at = NULL"), check=False)
    assert undone.returncode != 0 and check in undone.stderr, undone.stderr
    sql(change("policy.control", "kill_generation = 2, privacy_generation = 2, authority_generation = 2, stopped = false"))
    counts = sql("""
        SELECT (SELECT count(*) FROM identity.membership), (SELECT count(*) FROM identity.owner_setting),
               (SELECT count(*) FROM identity.factor), (SELECT count(*) FROM identity.challenge),
               (SELECT count(*) FROM identity.session), (SELECT count(*) FROM policy.control),
               (SELECT count(*) FROM policy."grant")
    """)
    assert counts.stdout.strip() == "3|1|3|1|3|1|3"

    # Every foreign key starts an index, so a parent change never scans a child table.
    # From the owner scope on, the index covers all its columns.
    bare = sql("""
        SELECT conrelid::regclass, conname FROM (
            SELECT *, CASE WHEN conrelid = 'identity.transaction_scope'::regclass OR connamespace = 'runtime'::regnamespace
                      THEN cardinality(conkey) ELSE 1 END AS width FROM pg_constraint
        ) AS k
        WHERE contype = 'f' AND connamespace::regnamespace::text IN ('identity', 'policy', 'runtime', 'ingest', 'evidence', 'privacy')
          AND NOT EXISTS (
              SELECT 1 FROM pg_index AS i WHERE i.indrelid = k.conrelid
              AND (i.indpred IS NULL OR pg_get_expr(i.indpred, i.indrelid) LIKE '(%_id IS NOT NULL)')
              AND i.indnkeyatts >= k.width AND (i.indkey::int2[])[0:k.width - 1] <@ k.conkey
          )
    """)
    assert bare.stdout.strip() == ""


@pytest.mark.parametrize("cluster", [PATCHED_BIN], indirect=True)
def test_identity_owner_scope(cluster):
    _, api_env, migration_env, client, admin_env = cluster
    run(sys.executable, "-m", "alembic", "upgrade", "head", env=migration_env)

    def sql(statement, *, check=True):
        return run(*client, "-v", "VERBOSITY=verbose", "-c", statement, env=admin_env, check=check)

    # Every table keeps forced row security. These are all the policies.
    tables = sql("""
        SELECT c.oid::regclass, pg_get_userbyid(relowner), relrowsecurity AND relforcerowsecurity,
               (SELECT string_agg(polname, ' ' ORDER BY polname) FROM pg_policy WHERE polrelid = c.oid)
        FROM pg_class AS c WHERE relkind = 'r' AND relnamespace::regnamespace::text IN ('identity', 'policy', 'runtime', 'ingest', 'evidence', 'privacy')
    """).stdout.splitlines()
    locked, add = "binder_lock binder_read", "identity_add"
    assert sorted(tables) == sorted(f"{name}|pip_schema_owner|t|{policies}" for name, policies in {
        "identity.account": f"{locked} {add} identity_change identity_read", "identity.auth_failure": "identity_all",
        "identity.challenge": "identity_all", "identity.factor": f"{add} identity_change identity_read",
        "identity.membership": f"{locked} {add} identity_lock identity_read",
        "identity.owner_setting": f"{add} scope_read", "identity.session": f"{locked} identity_all",
        "identity.setup_approval": "identity_all",
        "identity.transaction_scope": "binder_add binder_clear binder_read binder_read_old clean_read purge",
        "identity.workspace": f"binder_read {add}",
        "policy.control": f"{locked} {add} identity_change identity_read scope_read",
        'policy."grant"': locked,
        "runtime.attempt": "clean_read dispatch_read lease_add lease_change lease_read purge recover_change",
        "runtime.audit_event": f"dispatch_add {add} scope_add",
        "runtime.delivery": "clean_read close_change close_read lease_add lease_change lease_read purge",
        "runtime.job": f"{locked} claim_change claim_read clean_cancel clean_read dispatch_add dispatch_read lease_add "
                       "lease_change lease_read purge recover_change refresh_add refresh_cancel scope_add scope_read",
        "privacy.journal": "clean_read identity_add identity_read",
        "runtime.mutation_key": "clean clean_read purge scope_add scope_read", "privacy.deletion_record": "clean_add clean_change clean_read",
        "privacy.request": "clean_move clean_read purge scope_add scope_read",
        "runtime.outbox": "clean_read close_change close_read lease_add lease_change lease_read purge",
        "runtime.schedule": "binder_read dispatch_change dispatch_read",
        "evidence.observation": "clean_read purge scope_add scope_read", "ingest.artifact": "",
        "ingest.batch": "clean clean_lock clean_read purge scope_add scope_change scope_read",
        "ingest.preview_row": "clean clean_read purge scope_add scope_change scope_read",
        "ingest.receipt": "clean_read lease_read purge scope_add scope_read", "ingest.source": "clean_read scope_delete scope_lock scope_read",
    }.items())
    # These are all the rights of every role except the owner, on tables, columns, routines and schemas.
    rights = sql("""
        WITH found (thing, acl) AS (
            SELECT oid::regclass::text, relacl FROM pg_class
            WHERE relnamespace::regnamespace::text IN ('identity', 'policy', 'runtime', 'ingest', 'evidence', 'privacy')
            UNION ALL SELECT attrelid::regclass || '.' || attname, attacl FROM pg_attribute WHERE attrelid >= 16384
            UNION ALL SELECT oid::regproc::text, COALESCE(proacl, acldefault('f', proowner)) FROM pg_proc
            WHERE pronamespace::regnamespace::text IN ('identity', 'policy', 'runtime', 'ingest', 'evidence', 'privacy')
            UNION ALL SELECT nspname, nspacl FROM pg_namespace WHERE nspname IN ('identity', 'policy', 'runtime', 'ingest', 'evidence', 'privacy')
        ), entry AS (
            SELECT CASE grantee WHEN 0 THEN 'PUBLIC' ELSE pg_get_userbyid(grantee) END AS role, privilege_type, thing
            FROM found, aclexplode(acl)
        )
        SELECT role, privilege_type, string_agg(thing, ' ' ORDER BY thing COLLATE "C") FROM entry
        WHERE role <> 'pip_schema_owner' GROUP BY role, privilege_type
    """).stdout.splitlines()

    def columns(table, names):
        return [f"{table}.{name}" for name in names.split()]

    readers = [f"identity.scope_{name}" for name in ("authority", "job", "owner", "principal", "privacy", "workspace")]
    audit = columns("runtime.audit_event", "correlation_id id outcome reason_code target_token use_case")
    queued = "id input input_revision kind occurrence_key period_key"
    lockable = ("identity.account", "identity.membership", "identity.session", "policy.control", 'policy."grant"',
                "runtime.job")
    routines = [f"identity.{name}" for name in (
        "clear_attempt", "create_first_owner", "finish_recovery", "open_recovery", "open_setup", "recovery_account",
        "reserve_attempt", "secret_is_linked", "set_account_state", "setup_is_approved", "setup_is_open",
        "sound_clock", "start_journal")]
    deleting = [f"privacy.{name}" for name in (
        "cancel_source", "clear_ended_exports", "keep_digest", "number_entry", "purge_source", "set_recorded",
        "waiting_deletions")]
    sign_in = [f"identity.{name}" for name in (
        "count_code_try", "end_session", "finish_sign_in", "open_challenge", "set_automation", "sign_in_account",
        "touch_session")]
    expected = {
        ("pip_setup", "USAGE"): ["identity"],
        ("pip_setup", "EXECUTE"): routines,
        ("pip_sign_in", "USAGE"): ["identity"],
        ("pip_sign_in", "EXECUTE"): [*sign_in, "identity.reserve_attempt", "identity.sound_clock"],
        ("pip_identity", "USAGE"): ["identity", "policy", "privacy", "runtime"],
        ("pip_identity", "EXECUTE"): [*routines, *sign_in, "identity.end_authority"],
        ("pip_identity", "SELECT"): [
            "identity.auth_failure", "identity.challenge", "identity.session", "identity.setup_approval",
            *columns("identity.account", "credential_generation id login password_hash revision state"),
            *columns("identity.factor", "account_id id kind last_step recovery_hash revoked_at secret_ref used_at"),
            *columns("identity.membership", "id owner_id principal_id state workspace_id"),
            *columns("policy.control", "authority_generation kill_generation owner_id revision stopped workspace_id"),
            "privacy.journal.id",
        ],
        ("pip_identity", "UPDATE"): [
            "identity.membership.id", *columns("identity.account", "credential_generation revision state"),
            *columns("identity.factor", "last_step revoked_at used_at"),
            *columns("policy.control", "authority_generation kill_generation personal_generation revision stopped"),
            *columns("identity.challenge", "consumed_at tries"), *columns("identity.session", "revoked_at seen_at"),
        ],
        ("pip_identity", "DELETE"): ["identity.auth_failure", "identity.challenge", "identity.setup_approval"],
        ("pip_identity", "INSERT"): [
            "identity.auth_failure", "identity.challenge", "identity.session", "identity.setup_approval.proof_hash",
            "privacy.journal.id", *columns("identity.account", "id login password_hash state"),
            *columns("identity.workspace", "finance_home id name owner_id state"),
            *columns("identity.membership", "id owner_id principal_id role state workspace_id"),
            *columns("identity.owner_setting", "id owner_id workspace_id"),
            *columns("identity.factor", "account_id id kind last_step recovery_hash secret_ref"),
            *columns("policy.control", "id owner_id workspace_id"),
            *columns("runtime.audit_event",
                     "actor_kind actor_ref correlation_id id outcome owner_id use_case workspace_id"),
        ],
        ("pip_api", "USAGE"): ["evidence", "identity", "ingest", "policy", "privacy", "runtime"],
        ("pip_backup", "USAGE"): ["evidence", "identity", "ingest", "policy", "privacy", "runtime"],
        ("pip_backup", "SELECT"): [line.split("|")[0] for line in tables],  # Everything, and nothing but reading.
        ("pip_worker", "USAGE"): ["identity", "ingest", "privacy", "runtime"],
        ("pip_job_claimer", "USAGE"): ["identity", "runtime"],
        ("pip_job_claimer", "EXECUTE"): ["identity.job_may_run", "runtime.claim_job"],
        ("pip_job_claimer", "SELECT"): columns("runtime.job", "attempts due_at id kind lease_token priority state"),
        ("pip_job_claimer", "UPDATE"): columns(
            "runtime.job", "attempts lease_expires_at lease_proof_hash lease_token state"),
        ("pip_schedule_dispatcher", "USAGE"): ["identity", "runtime"],
        ("pip_schedule_dispatcher", "EXECUTE"): [
            "identity.lock_passed_job", "identity.lock_schedule_authority", "identity.scope_principal",
            "runtime.close_notices",
            "runtime.dispatch_schedules", "runtime.recover_jobs", "runtime.refresh_job"],
        ("pip_schedule_dispatcher", "SELECT"): [
            *columns("runtime.schedule",
                     "due_at enabled grant_id id kind owner_id period_rule revision time_zone workspace_id"),
            *columns("runtime.job", "attempts due_at grant_id id input_revision kind lease_expires_at lease_token "
                                    "occurrence_key owner_id period_key principal_id priority privacy_generation "
                                    "refresh_generation schedule_id state workspace_id"),
            *columns("runtime.attempt", "finished_at job_id lease_token owner_id workspace_id"),
            *columns("runtime.outbox", "id owner_id state workspace_id"),
            *columns("runtime.delivery", "outbox_id owner_id state workspace_id"),
        ],
        ("pip_schedule_dispatcher", "INSERT"): [
            *columns("runtime.job", "authority_generation due_at grant_id id input input_revision kind occurrence_key "
                                    "owner_id period_key principal_id priority privacy_generation "
                                    "refresh_generation schedule_id workspace_id"),
            *columns("runtime.audit_event", "actor_kind actor_ref correlation_id id outcome owner_id reason_code "
                                            "target_token use_case workspace_id"),
        ],
        ("pip_schedule_dispatcher", "UPDATE"): [
            "runtime.schedule.due_at", "runtime.outbox.state", "runtime.delivery.state",
            *columns("runtime.job", "lease_expires_at lease_proof_hash state"),
            *columns("runtime.attempt", "finished_at outcome reason_code")],
        ("pip_scope_binder", "USAGE"): ["identity", "policy", "runtime"],
        ("pip_api", "EXECUTE"): [*readers, "identity.bind_session", "identity.scope_has_fresh_proof"],
        ("pip_worker", "EXECUTE"): [*readers, *deleting, "ingest.source_is_open", "identity.bind_job", "identity.clear_old_scopes", "runtime.claim_job",
                                    "runtime.clear_old_records", "runtime.close_notices", "runtime.dispatch_schedules", "runtime.recover_jobs", "runtime.refresh_job"],
        ("pip_scope_binder", "EXECUTE"): [*readers, "identity.bind_job", "identity.bind_session",
                                          "identity.clear_old_scopes", "identity.job_may_run",
                                          "identity.lock_passed_job", "identity.lock_schedule_authority",
                                          "identity.scope_has_fresh_proof"],
        ("pip_scope_binder", "DELETE"): ["identity.transaction_scope"],
        ("pip_api", "INSERT"): [
            *audit,
            *columns("ingest.batch", "domain input_hash parser_version rights_revision schema_version source_id"),
            *columns("ingest.receipt",
                     "batch_id committed_count id job_id owner_id preview_revision selection_hash workspace_id"),
            *columns("runtime.job", queued),
            *columns("runtime.mutation_key", "client_key operation receipt_ref request_digest response_kind"),
            *columns("ingest.preview_row", "batch_id owner_id proposed reason revision row_no state workspace_id"),
            *columns("evidence.observation", "available_at content_hash effective_at id owner_id payload prior_id quality "
                     "revision rights_revision source_id source_item subject_key subject_kind workspace_id"),
            *columns("privacy.request", "kind scope_token state"),
        ],
        ("pip_record_cleaner", "USAGE"): ["evidence", "identity", "ingest", "privacy", "runtime"],
        ("pip_record_cleaner", "EXECUTE"): ["ingest.source_is_open", "runtime.clear_old_records", *deleting],
        ("pip_record_cleaner", "SELECT"): [
            *columns("ingest.source", "id rights_state"),
            *columns("ingest.batch", "created_at id owner_id source_id state workspace_id"),
            *columns("ingest.preview_row", "batch_id created_at id owner_id workspace_id"),
            *columns("ingest.receipt", "batch_id id job_id owner_id workspace_id"),
            *columns("evidence.observation", "id owner_id revision source_id workspace_id"),
            *columns("runtime.mutation_key", "expires_at id receipt_ref"),
            *columns("runtime.outbox", "id payload_ref"), *columns("runtime.delivery", "attempt_key outbox_id"),
            *columns("runtime.job", "id input owner_id state workspace_id"), "runtime.attempt.job_id",
            "identity.transaction_scope.job_id",
            *columns("privacy.request", "confirmed_at expires_at id kind owner_id scope_token state workspace_id"),
            "privacy.journal.id",
            *columns("privacy.deletion_record", "cutoff digest journal_id journal_seq prior_digest request_id")],
        ("pip_record_cleaner", "INSERT"): columns(
            "privacy.deletion_record", "cutoff journal_id journal_seq owner_id prior_digest request_id target_token "
                                       "workspace_id"),
        ("pip_record_cleaner", "UPDATE"): [
            "ingest.batch.id", "privacy.request.state", *columns("privacy.deletion_record", "completed_at digest"),
            *columns("runtime.job", "lease_expires_at lease_proof_hash state")],
        ("pip_record_cleaner", "DELETE"): [
            "evidence.observation", "identity.transaction_scope", "ingest.batch", "ingest.preview_row",
            "ingest.receipt", "privacy.request", "runtime.attempt", "runtime.delivery", "runtime.job",
            "runtime.mutation_key", "runtime.outbox"],
        ("pip_api", "UPDATE"): [
            *columns("ingest.source", "id rights_state"), "ingest.preview_row.receipt_id", *columns("ingest.batch", "preview_revision state")],
        ("pip_worker", "INSERT"): [
            *audit, *columns("runtime.attempt", "job_id lease_token"), *columns("runtime.job", queued),
            *columns("runtime.outbox", "consumer event_key id payload_ref purpose result_revision"),
            *columns("runtime.delivery", "attempt_key attempt_no channel id outbox_id"),
        ],
        ("pip_worker", "UPDATE"): [
            *columns("runtime.attempt", "finished_at outcome reason_code"),
            *columns("runtime.job", "due_at lease_expires_at lease_proof_hash result state"),
            *columns("runtime.delivery", "completed_at state"), "runtime.outbox.state"],
        ("pip_scope_binder", "INSERT"): ["identity.transaction_scope"],
        ("pip_api", "SELECT"): [
            "identity.owner_setting", "policy.control.revision", "policy.control.stopped", "evidence.observation", "ingest.batch", "ingest.preview_row", "ingest.receipt",
            "ingest.source", *columns("runtime.job", "attempts created_at due_at id kind period_key state"),
            *columns("runtime.mutation_key", "client_key operation request_digest"),
            *columns("privacy.request", "confirmed_at expires_at id kind scope_token state")],
        ("pip_worker", "SELECT"): [
            "identity.owner_setting",
            *columns("runtime.attempt", "finished_at job_id lease_token"),
            *columns("runtime.job", "attempts id input input_revision lease_expires_at lease_token period_key state"),
            *columns("ingest.receipt", "batch_id committed_count"),
            *columns("runtime.outbox", "expires_at id privacy_generation state"),
            *columns("runtime.delivery", "attempt_key attempt_no id outbox_id state"),
        ],
        ("pip_scope_binder", "SELECT"): [
            "identity.transaction_scope",
            *columns("identity.workspace", "id state"),
            *columns("identity.account", "credential_generation id state"),
            *columns("identity.membership", "id owner_id principal_id state workspace_id"),
            *columns("identity.session", "account_id code_verified_at expires_at generation id membership_id "
                     "password_verified_at revoked_at seen_at token_hash"),
            *columns("policy.control",
                     "authority_generation id owner_id personal_generation privacy_generation stopped workspace_id"),
            *columns('policy."grant"', "expires_at id owner_id purpose revoked_at service_key target_kind target_ref "
                                       "valid_from workspace_id"),
            *columns("runtime.job", "authority_generation grant_id id input kind lease_expires_at lease_proof_hash "
                                    "lease_token owner_id principal_id privacy_generation state workspace_id"),
            *columns("runtime.schedule", "grant_id id kind owner_id workspace_id"),
        ],
        ("pip_scope_binder", "UPDATE"): [f"{table}.id" for table in lockable],
    }
    assert sorted(rights) == sorted(f"{role}|{right}|{' '.join(sorted(things))}"
                                    for (role, right), things in expected.items())

    one, two = uid(1), uid(2)
    home, side, other = uid(11), uid(12), uid(21)
    member, side_member, other_member = uid(31), uid(32), uid(33)
    session_one, session_side, session_two = uid(51), uid(52), uid(53)
    good_hash = "'$argon2id$v=19$m=65536,t=3,p=1$bQHtEPEqGMHjJiQyFW2GTw$ztEcMhKqwWt2xjNeylbX1Kd/VogrWKrkG+lOLSX7YYQ'"
    hour = "now() + interval '1 hour'"

    def raw(name):
        """A made-up 32-byte proof. The tables hold only its hash."""
        return f"sha256('{name}')"

    def scoped(table, owner=one, workspace=home, **values):
        return insert(table, **{"id": "gen_random_uuid()", "owner_id": owner, "workspace_id": workspace, **values})

    def session(number, account, membership, name):
        return insert("identity.session", id=number, account_id=account, membership_id=membership,
                      token_hash=f"sha256({raw(name)})", auth_level=2, generation=1, password_verified_at="now()",
                      code_verified_at="now()", seen_at="now()", expires_at=hour)

    def grant(number, **values):
        return scoped('policy."grant"', **{
            "id": number, "service_key": "'job_runner'", "purpose": "'test_run'",
            "target_kind": "'identity.workspace'", "target_ref": home, "valid_from": "now()", **values,
        })

    def job(number, **values):
        return scoped("runtime.job", **{
            "id": number, "kind": "'test_run'", "occurrence_key": f"'{number[-5:-1]}'", "period_key": "'2026-12-30'",
            "authority_generation": 1, "privacy_generation": 1, "input_revision": 1, "input": "'{}'",
            "due_at": "now()", **values,
        })

    def lease(number, name, seconds=600, **values):
        fields = {"state": "'running'", "lease_token": "lease_token + 1", "attempts": "attempts + 1",
                  "lease_expires_at": f"clock_timestamp() + interval '{seconds} seconds'",
                  "lease_proof_hash": f"sha256({raw(name)})", **values}
        return f"UPDATE runtime.job SET {', '.join(f'{k} = {v}' for k, v in fields.items())} WHERE id = {number}"

    own_job, granted_job, other_job, waiting_job = uid(71), uid(72), uid(73), uid(74)
    good_grant = uid(61)
    # Each has one fault. The job that uses grant n has the number n + 100.
    bad_grants = {
        62: {"service_key": "'price_reader'"},
        63: {"purpose": "'other_run'"},
        64: {"target_kind": "'ingest.source'"},
        65: {"target_ref": side},
        66: {"valid_from": hour},
        67: {"valid_from": "now() - interval '2 hours'", "expires_at": "now() - interval '1 hour'"},
        68: {"revoked_at": "now()"},
        69: {"service_key": "NULL", "principal_id": one},
    }
    sql(";".join([
        *(insert("identity.account", id=number, login=f"'{name}@example.invalid'", password_hash=good_hash, state="'active'")
          for number, name in ((one, "owner-iris"), (two, "owner-two"))),
        insert("identity.workspace", id=home, owner_id=one, name="'Home'", state="'active'", finance_home="true"),
        insert("identity.workspace", id=side, owner_id=one, name="'Side'", state="'active'"),
        insert("identity.workspace", id=other, owner_id=two, name="'Other'", state="'active'", finance_home="true"),
        *(scoped("identity.membership", owner, place, id=number, principal_id=owner, role="'owner'", state="'active'")
          for owner, place, number in ((one, home, member), (one, side, side_member), (two, other, other_member))),
        scoped("identity.owner_setting", stock_cap_inr=1000),
        scoped("identity.owner_setting", two, other, stock_cap_inr=2000),
        scoped("policy.control", stopped="false"),
        scoped("policy.control", one, side),
        scoped("policy.control", two, other, stopped="false"),
        session(session_one, one, member, "one"),
        session(session_side, one, side_member, "side"),
        session(session_two, two, other_member, "two"),
        grant(good_grant),
        *(grant(uid(number), revision=number, **values) for number, values in bad_grants.items()),
        job(own_job, principal_id=one),
        job(granted_job, grant_id=good_grant),
        job(waiting_job, grant_id=good_grant),
        job(other_job, owner=two, workspace=other, principal_id=two),
        lease(own_job, "own-job"),
        lease(granted_job, "granted-job"),
        lease(other_job, "other-job"),
        *(job(uid(number + 100), grant_id=uid(number)) for number in bad_grants),
        *(lease(uid(number + 100), f"bad-{number}") for number in bad_grants),
    ]))

    logins = {"pip_api": api_env["PIP_PHASE1_DB_PASSWORD"], "pip_worker": api_env["PIP_PHASE1_WORKER_PASSWORD"]}

    def script(role, text):
        """Run the text on one connection. Each step prints its rows or the code of its error."""
        done = run(*client, "-q", "-U", role, input_text="\\set ON_ERROR_STOP off\n" + text,
                   env={**admin_env, "PGPASSWORD": logins[role]})
        return done.stdout.split(), done.stderr

    def steps(*statements):
        return "".join(f"{text};\n\\if :ERROR\n\\echo :SQLSTATE\n\\endif\n" for text in statements)

    def tried(role, bind, *statements, begin="BEGIN"):
        """Bind in a new transaction, run the statements and roll back."""
        return script(role, steps(begin, bind, *statements, "ROLLBACK"))[0]

    def bind(name):
        return f"DO $$ BEGIN PERFORM identity.bind_session({raw(name)}); END $$"

    def bind_job(number, name):
        return f"DO $$ BEGIN PERFORM identity.bind_job({number}, {raw(name)}); END $$"

    def pick(owner, workspace):
        return (f"DO $$ BEGIN PERFORM set_config('app.owner_id', {owner}, true), "
                f"set_config('app.workspace_id', {workspace}, true); END $$")

    caps = "SELECT 'cap', stock_cap_inr FROM identity.owner_setting"
    refused, denied, aborted = "28000", "42501", "25P02"

    # One reused connection: owner one, no scope, owner two, rolled back, no scope.
    reused, errors = script("pip_api", steps(
        caps, "BEGIN", bind("one"), caps, "COMMIT", caps, "BEGIN", caps, "COMMIT",
        "BEGIN", bind("two"), caps, "ROLLBACK", caps,
        # The selectors stay empty strings here, which must not become an error.
        "SELECT 'empty', current_setting('app.owner_id', true) = ''", "BEGIN", bind("one"), caps, "COMMIT",
    ))
    assert reused == ["cap|1000.00", "cap|2000.00", "empty|t", "cap|1000.00"], errors

    # The selectors alone give nothing, and a changed one gives nothing.
    none = "SELECT 1"
    whose = "SELECT identity.scope_owner(), identity.scope_workspace(), identity.scope_principal(), identity.scope_job()"
    bare = {number: number.strip("'") for number in (one, two, home, other, own_job, granted_job)}
    assert tried("pip_api", bind("one"), whose) == [f"{bare[one]}|{bare[home]}|{bare[one]}|"]
    assert tried("pip_api", pick(one, home), caps) == []
    assert tried("pip_api", bind("one"), pick(two, other), caps) == []
    assert tried("pip_api", bind("one"), pick(one, other), caps) == []
    assert tried("pip_api", bind("one"), pick("''", "''"), caps) == []
    for value in ("'not-an-id'", "'1'"):
        codes, errors = script("pip_api", steps("BEGIN", bind("one"), pick(value, home), caps, "ROLLBACK"))
        assert codes == ["22023"] and value.strip("'") + '"' not in errors, errors
    # A side workspace has no settings row, and its session cannot see the home one.
    assert tried("pip_api", bind("side"), caps) == []

    # One transaction takes one scope. A bind that is undone gives nothing and may be repeated.
    assert tried("pip_api", bind("one"), bind("two"), caps) == ["23505", aborted]
    assert tried("pip_api", bind("one"), bind("one")) == ["23505"]
    undone = ("SAVEPOINT a", bind("one"), caps, "ROLLBACK TO a", caps, bind("two"), caps)
    assert tried("pip_api", none + " WHERE false", *undone) == ["cap|1000.00", "cap|2000.00"]
    assert tried("pip_api", bind("one"), "SAVEPOINT a", caps, "RELEASE a", caps) == ["cap|1000.00"] * 2
    assert tried("pip_api", bind("one"), begin="BEGIN READ ONLY") == ["25006"]
    for level in ("REPEATABLE READ", "SERIALIZABLE"):
        assert tried("pip_api", bind("one"), begin=f"BEGIN ISOLATION LEVEL {level}") == [refused]

    # A wrong proof, a stored hash used as a proof and an identifier are all refused alike.
    for proof in (raw("nobody"), f"sha256({raw('one')})", "''::bytea", "NULL", f"uuid_send({session_one})"):
        text = f"DO $$ BEGIN PERFORM identity.bind_session({proof}); END $$"
        codes, errors = script("pip_api", steps("BEGIN", text, "ROLLBACK"))
        assert codes == [refused] and "The scope was refused" in errors, errors
    for number, name in ((own_job, "granted-job"), (granted_job, "own-job"), (other_job, "own-job"),
                         (waiting_job, "own-job"), (uid(99), "own-job"), ("NULL", "own-job")):
        assert tried("pip_worker", bind_job(number, name)) == [refused], (number, name)

    # A worker reads the limits of the bound owner and changes nothing.
    assert tried("pip_worker", bind_job(own_job, "own-job"), caps, whose) == [
        "cap|1000.00", f"{bare[one]}|{bare[home]}|{bare[one]}|{bare[own_job]}"]
    assert tried("pip_worker", bind_job(granted_job, "granted-job"), caps, whose) == [
        "cap|1000.00", f"{bare[one]}|{bare[home]}||{bare[granted_job]}"]
    assert tried("pip_worker", bind_job(other_job, "other-job"), caps) == ["cap|2000.00"]
    for number in bad_grants:
        assert tried("pip_worker", bind_job(uid(number + 100), f"bad-{number}")) == [refused], bad_grants[number]

    # Neither login can do more than its list of rights.
    def add_audit(**values):
        return insert("runtime.audit_event", **{
            "id": "gen_random_uuid()", "correlation_id": uid(91), "use_case": "'settings.read'", "outcome": "'allowed'",
            **values,
        })

    forbidden = (
        "SELECT * FROM identity.session", "SELECT * FROM identity.account", "SELECT * FROM identity.transaction_scope",
        "SELECT * FROM policy.control", "SELECT * FROM runtime.schedule", "SELECT * FROM runtime.audit_event",
        "SELECT lease_proof_hash FROM runtime.job", "SELECT result FROM runtime.job",
        "UPDATE identity.owner_setting SET stock_cap_inr = 1", "DELETE FROM identity.owner_setting",
        "UPDATE runtime.job SET attempts = 0", "UPDATE runtime.job SET lease_token = 9",
        "DELETE FROM runtime.job", "DELETE FROM runtime.attempt", "UPDATE runtime.audit_event SET outcome = 'failed'",
        "DELETE FROM runtime.audit_event", "TRUNCATE runtime.audit_event",
        "SET ROLE pip_scope_binder", "SET ROLE pip_schema_owner", "CREATE TABLE identity.extra ()",
        add_audit() + " RETURNING id", add_audit(owner_id=two), add_audit(actor_kind="'operator'"),
        add_audit(actor_ref=two), add_audit(occurred_at="now()"),
        job(uid(98), principal_id=one),
    )
    for role, binder, foreign in (
        ("pip_api", bind("one"), bind_job(own_job, "own-job")),
        ("pip_worker", bind_job(own_job, "own-job"), bind("one")),
    ):
        attempts = (*forbidden, foreign)
        codes, _ = script(role, "".join(
            f"\\echo try\n{steps('BEGIN', binder, statement, 'ROLLBACK')}" for statement in attempts
        ))
        results = " ".join(codes).split("try")[1:]
        assert [(text, code.strip()) for text, code in zip(attempts, results, strict=True)] == [
            (text, denied) for text in attempts], role
    for statement in ("SELECT input FROM runtime.job", "UPDATE runtime.job SET state = 'done'"):
        assert tried("pip_api", bind("one"), statement) == [denied]
    # A worker sees and changes the one job whose lease it proved, and nothing without a proof.
    which = "SELECT id FROM runtime.job"
    assert tried("pip_worker", bind_job(own_job, "own-job"), which) == [bare[own_job]]
    assert tried("pip_worker", none + " WHERE false", which) == []
    assert tried("pip_worker", bind_job(own_job, "own-job"),
                 "UPDATE runtime.job SET lease_expires_at = clock_timestamp() + interval '61 seconds'") == [denied]
    seen = "SELECT count(*), bool_and(kind = 'test_run') FROM runtime.job"
    assert tried("pip_api", bind("one"), seen) == [f"{3 + len(bad_grants)}|t"]
    assert tried("pip_api", bind("two"), seen) == ["1|t"]
    assert tried("pip_api", none + " WHERE false", seen) == ["0|"]

    # The binder can lock a row it checks and cannot change it, and it holds no other role.
    binder_only = f"UPDATE identity.session SET id = id WHERE id = {session_one}"
    changed = sql(f"BEGIN; SET LOCAL ROLE pip_scope_binder; {binder_only}", check=False)
    assert changed.returncode != 0 and "row-level security" in changed.stderr, changed.stderr

    # The database names the actor and the time. Without a scope nothing is written.
    assert tried("pip_api", none + " WHERE false", add_audit()) == [denied]
    assert tried("pip_api", bind("one"), pick(two, other), add_audit()) == [denied]
    for role, text in (("pip_api", bind("two")), ("pip_worker", bind_job(own_job, "own-job")),
                       ("pip_worker", bind_job(granted_job, "granted-job"))):
        assert script(role, steps("BEGIN", text, add_audit(), "COMMIT"))[0] == []
    written = sql("""
        SELECT owner_id, actor_kind, actor_ref FROM runtime.audit_event
        WHERE occurred_at BETWEEN now() - interval '1 minute' AND clock_timestamp() ORDER BY occurred_at
    """).stdout.splitlines()
    assert written == [f"{bare[two]}|account|{bare[two]}", f"{bare[one]}|service|{bare[own_job]}",
                       f"{bare[one]}|service|{bare[granted_job]}"]

    # Each change ends the authority. The fixture makes it, tries the bind and puts the rows back.
    def set_row(table, values, number=None):
        return f"UPDATE {table} SET {values}" + (f" WHERE id = {number}" if number else "")

    def after(change, role, *binders):
        """Commit a change with the triggers off, try each bind as the login, then restore the row."""
        table = change.split()[1]
        sql(f"CREATE TABLE public.kept AS SELECT * FROM {table}")
        try:
            sql(f"SET session_replication_role = replica; {change}")
            return script(role, "".join(steps("BEGIN", binder, "ROLLBACK") for binder in binders))[0]
        finally:
            names = sql(f"SELECT string_agg(attname, ', ') FROM pg_attribute WHERE attrelid = '{table}'::regclass "
                        "AND attnum > 0 AND NOT attisdropped AND attgenerated = ''").stdout.strip()
            sql(f"SET session_replication_role = replica; UPDATE {table} AS t SET ({names}) = "
                f"(SELECT {names} FROM public.kept AS k WHERE k.id = t.id); DROP TABLE public.kept")

    session_table, control, membership = "identity.session", "policy.control", "identity.membership"
    assert after(set_row(control, "stopped = true"), "pip_api", bind("one")) == []
    for change in (
        set_row(session_table, "revoked_at = now()", session_one),
        set_row(session_table, "seen_at = now() - interval '31 minutes'", session_one),
        set_row(session_table, "created_at = now() - interval '13 hours', expires_at = now() - interval '1 hour', "
                               "seen_at = now() - interval '2 hours', password_verified_at = now() - interval '13 hours', "
                               "code_verified_at = now() - interval '13 hours'", session_one),
        set_row(membership, "state = 'revoked', revoked_at = now()", member),
        set_row("identity.account", "state = 'disabled'", one),
        set_row("identity.account", "credential_generation = 2", one),
        f"UPDATE {control} SET workspace_id = {uid(97)} WHERE workspace_id = {home}",
    ):
        assert after(change, "pip_api", bind("one")) == [refused], change
    both = bind_job(own_job, "own-job"), bind_job(granted_job, "granted-job")
    running = " WHERE state = 'running'"
    for change in (
        set_row(control, "stopped = true"), set_row(control, "authority_generation = 2"),
        set_row(control, "privacy_generation = 2"), set_row("runtime.job", "lease_expires_at = now()") + running,
        set_row("runtime.job", "state = 'done', lease_expires_at = NULL, lease_proof_hash = NULL"),
        set_row("runtime.job", "lease_token = lease_token + 1, lease_proof_hash = sha256(id::text::bytea)") + running,
    ):
        assert after(change, "pip_worker", *both) == [refused] * 2, change
    for change in (set_row(membership, "state = 'revoked', revoked_at = now()", member),
                   set_row("identity.account", "state = 'disabled'", one)):
        # A service job does not depend on a person, so only the first bind is refused.
        assert after(change, "pip_worker", *both, "SELECT 'end'") == [refused, "end"], change

    # A scope that expires during its transaction gives nothing from the next statement on.
    sql(lease(waiting_job, "short", seconds=3))
    text = steps("BEGIN", bind_job(waiting_job, "short"), caps, "DO $$ BEGIN PERFORM pg_sleep(3.1); END $$", caps,
                 whose, add_audit(), "ROLLBACK", "BEGIN", bind_job(waiting_job, "short"), "ROLLBACK")
    assert script("pip_worker", text)[0] == ["cap|1000.00", "|||", denied, refused]
    # The next worker gets a new proof, and the earlier proof stops working.
    sql(lease(waiting_job, "second"))
    assert tried("pip_worker", bind_job(waiting_job, "short")) == [refused]
    assert tried("pip_worker", bind_job(waiting_job, "second"), caps) == ["cap|1000.00"]

    # A revocation waits for the transaction that is using the authority.
    api_client = [*client, "-U", "pip_api"]
    api_login = {**admin_env, "PGPASSWORD": logins["pip_api"]}
    end_session = set_row(session_table, "revoked_at = now()", session_one)
    with held(api_client, api_login, sql, bind("one")):
        for change in (end_session, set_row("identity.account", "credential_generation = 2", one),
                       set_row(control, "authority_generation = 2") + f" WHERE owner_id = {one}"):
            blocked = sql(f"SET lock_timeout = '300ms'; {change}", check=False)
            assert blocked.returncode != 0 and "55P03" in blocked.stderr, blocked.stderr
        # Another request in the same session does not wait.
        assert tried("pip_api", bind("one"), caps, begin="SET lock_timeout = '300ms'; BEGIN") == ["cap|1000.00"]
    worker_login = {**admin_env, "PGPASSWORD": logins["pip_worker"]}
    with held([*client, "-U", "pip_worker"], worker_login, sql, bind_job(granted_job, "granted-job")):
        for change in (set_row('policy."grant"', "revoked_at = now()", good_grant),
                       set_row(control, "stopped = true") + f" WHERE owner_id = {one}",
                       lease(granted_job, "next")):
            blocked = sql(f"SET lock_timeout = '300ms'; {change}", check=False)
            assert blocked.returncode != 0 and "55P03" in blocked.stderr, blocked.stderr
        # A second transaction of the same job waits at the bind, so the two cannot block each other later.
        waited = tried("pip_worker", bind_job(granted_job, "granted-job"), begin="SET lock_timeout = '300ms'; BEGIN")
        assert waited == ["55P03"]
        assert tried("pip_worker", bind_job(own_job, "own-job"), begin="SET lock_timeout = '300ms'; BEGIN") == []
    # A bind that waits for a revocation is refused once it is committed.
    with held(client, admin_env, sql, end_session) as holder:
        with subprocess.Popen([*api_client, "-v", "VERBOSITY=verbose", "-c", bind("one")], cwd=ROOT, env=api_login,
                              text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as waiting:
            wait_for(sql, "wait_event_type = 'Lock'")
            holder.stdin.write("COMMIT;\n")
            holder.stdin.flush()
            _, refusal = waiting.communicate(timeout=20)
    assert waiting.returncode != 0 and refused in refusal, refusal
    assert tried("pip_api", bind("side")) == []
    # The scope insert waits for its workspace. A deadline that passes during that wait refuses the bind.
    scopes = "SELECT count(*) FROM identity.transaction_scope"
    before = sql(scopes).stdout
    sql(f"SET session_replication_role = replica; {lease(waiting_job, 'late', seconds=6)}; "
        + set_row(session_table, "seen_at = clock_timestamp() - interval '29 minutes 54 seconds'", session_side))
    with held(client, admin_env, sql, f"SELECT FROM identity.workspace WHERE id IN ({home}, {side}) FOR UPDATE"):
        late = [
            subprocess.Popen([*client, "-U", role, "-v", "VERBOSITY=verbose", "-c", text], cwd=ROOT, text=True,
                             env={**admin_env, "PGPASSWORD": logins[role]}, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            for role, text in (("pip_api", bind("side")), ("pip_worker", bind_job(waiting_job, "late")))
        ]
        for role in logins:
            wait_for(sql, f"wait_event_type = 'Lock' AND usename = '{role}' AND query LIKE '%bind_%'")
        time.sleep(6)
    for process in late:
        _, refusal = process.communicate(timeout=20)
        assert process.returncode != 0 and refused in refusal and "require_live_scope" in refusal, refusal
    assert sql(scopes).stdout == before

    # Invalid jobs, schedules and scopes are refused by the tables themselves.
    check, unique, missing = "23514", "23505", "23503"

    def schedule(**values):
        return scoped("runtime.schedule", **{
            "kind": "'test_run'", "period_rule": "'daily 18:30'", "time_zone": "'Asia/Kolkata'", "grant_id": good_grant,
            "due_at": "now()", **values,
        })

    def scope(**values):
        return scoped("identity.transaction_scope", **{
            "backend_pid": 1, "transaction_id": "'1'", "principal_id": one, "session_id": session_side,
            "purpose": "'session'", "authority_generation": 1, "expires_at": hour, **values,
        })

    new = uid(95)
    by_owner = {"principal_id": one}
    released = "lease_expires_at = NULL, lease_proof_hash = NULL"
    refusals = (
        (job(new), check),
        (job(new, principal_id=one, grant_id=good_grant), check),
        (job(new, principal_id=two), missing),
        (job(new, owner=two, workspace=other, grant_id=good_grant), missing),
        (job(new, owner=two, workspace=home, principal_id=two), missing),
        (schedule(id=uid(81)) + "; " + job(new, principal_id=one, schedule_id=uid(81)), check),
        (schedule(id=uid(81)) + "; " + job(new, owner=two, workspace=other, principal_id=two, schedule_id=uid(81)), check),
        (job(new, principal_id=one, occurrence_key=f"'{own_job[-5:-1]}'"), unique),
        *((job(new, **by_owner, **{name: value}), check) for name, value in (
            ("state", "'running'"), ("state", "'done'"), ("state", "'lost'"), ("attempts", 1), ("lease_token", 1),
            ("lease_expires_at", hour), ("lease_proof_hash", raw("x")), ("result", "'{}'"), ("input", "'[]'"),
            ("input", "jsonb_build_object('a', repeat('x', 65536))"), ("kind", "'Test run'"), ("occurrence_key", "' '"),
            ("due_at", "'infinity'"), ("authority_generation", 0), ("privacy_generation", 0), ("input_revision", 0),
            ("refresh_generation", 0),
        )),
        *((set_row("runtime.job", values, own_job), check) for values in (
            "input = '{\"a\": 1}'", "kind = 'other_run'", f"principal_id = NULL, grant_id = {good_grant}",
            "authority_generation = 2", "input_revision = 2", "lease_token = 0", "attempts = 0",
            "lease_token = lease_token + 1", f"lease_proof_hash = {raw('x')}", "lease_expires_at = 'infinity'",
            "lease_expires_at = NULL", "state = 'queued'", "lease_proof_hash = '\\x00'",
        )),
        (lease(own_job, "x", lease_token="lease_token"), check),
        *((set_row("runtime.job", f"state = '{ended}', {released}", own_job) + "; "
           + set_row("runtime.job", values, own_job), check)
          for ended in ("done", "failed", "superseded", "cancelled")
          for values in ("state = 'queued'", "priority = 1", "result = '{\"a\": 1}'")),
        (set_row("runtime.job", f"state = 'queued', {released}", own_job), check),
        *((job(new, **by_owner) + "; " + set_row("runtime.job", f"state = '{state}'", new), check)
          for state in ("done", "failed", "superseded", "retry_wait")),
        *((set_row("runtime.job", f"state = 'retry_wait', {released}", own_job) + "; "
           + set_row("runtime.job", f"state = '{state}'", own_job), check)
          for state in ("queued", "done", "failed", "superseded")),
        (schedule(grant_id=uid(99)), missing),
        (schedule(owner=two, workspace=other), missing),
        (schedule() + "; " + schedule(), unique),
        (schedule(due_at="'infinity'"), check),
        (schedule(time_zone="' '"), check),
        (scope(session_id="NULL"), check),
        (scope(job_id=own_job, lease_token=1), check),
        (scope(principal_id="NULL"), check),
        (scope(principal_id=two), missing),
        # Both people exist and both rows are in scope, but the session belongs to the other one.
        (scope(session_id=session_two), missing),
        (scope(session_id="NULL", job_id=own_job), check),
        (scope(session_id="NULL", job_id=other_job, lease_token=1), missing),
        (scope(lease_token=1), check),
        (scope(expires_at="'infinity'"), check),
        (scope() + "; " + scope(), unique),
        *((add_audit(owner_id=one, workspace_id=home, **{"actor_kind": "'operator'", **values}), check) for values in (
            {"actor_kind": "'account'"}, {"actor_kind": "'robot'"}, {"outcome": "'maybe'"}, {"use_case": "'A b'"},
            {"reason_code": "'A b'"}, {"occurred_at": "'infinity'"},
        )),
        (add_audit(owner_id=one, workspace_id=other, actor_kind="'operator'"), missing),
    )
    assert_refused(client, admin_env, refusals)
    # Valid rows pass, so the refusals above come from the changed value.
    renew = set_row("runtime.job", "lease_expires_at = clock_timestamp() + interval '60 seconds'", own_job)
    sql(";".join((
        "BEGIN", job(new, principal_id=one), schedule(), scope(), renew, lease(own_job, "third"),
        set_row("runtime.job", f"state = 'retry_wait', {released}", own_job), lease(own_job, "fourth"),
        set_row("runtime.job", f"state = 'done', result = '{{}}', {released}", own_job),
        job(uid(96), principal_id=one), set_row("runtime.job", "state = 'cancelled'", uid(96)),
        add_audit(owner_id=one, workspace_id=home, actor_kind="'operator'"), "ROLLBACK",
    )))


@pytest.mark.parametrize("cluster", [PATCHED_BIN], indirect=True)
def test_identity_first_owner_setup(cluster, monkeypatch, tmp_path, capsys):
    _, _, migration_env, client, admin_env = cluster
    run(sys.executable, "-m", "alembic", "upgrade", "head", env=migration_env)

    def sql(statement, *, check=True):
        return run(*client, "-v", "VERBOSITY=verbose", "-c", statement, env=admin_env, check=check)

    password = secrets.token_hex(32)
    run(*client, input_text=f"ALTER ROLE pip_setup PASSWORD '{password}'", env=admin_env)
    monkeypatch.setenv("PIP_PHASE1_SETUP_PASSWORD", password)
    monkeypatch.setenv("PIP_PHASE1_DB_PORT", str(DB_PORT))
    # The real cost is checked in the credential tests. This one keeps the run short.
    monkeypatch.setattr(credentials, "_hasher", PasswordHasher(time_cost=1, memory_cost=8, parallelism=1))

    # Secrets go to Windows under a test name. Each one saved is removed at the end.
    monkeypatch.setattr(secret_store, "PREFIX", f"PIP test {secrets.token_hex(4)}")
    saved, shown_secrets, secret_of = set(), [], {}
    save, address = secret_store.save, credentials.authenticator_address

    def record_address(login, secret):
        shown_secrets.append(secret)
        secret_of[login] = secret
        return address(login, secret)

    monkeypatch.setattr(secret_store, "save", lambda name, secret: (saved.add(name), save(name, secret)))
    monkeypatch.setattr(credentials, "authenticator_address", record_address)
    monkeypatch.setattr(journal, "FOLDER", tmp_path / "journal")
    monkeypatch.delenv("PIP_CHECKPOINT_FOLDER", raising=False)

    def stored(name):
        try:
            return secret_store.load(name)
        except LookupError:
            return None

    def kept_secrets():
        """Name the authenticator secrets that are in Windows now."""
        return {name for name in saved if name.startswith("authenticator/") and stored(name)}

    engine = create_database_engine(SETUP_ROLE)
    mailbox, login, chosen = "Owner.One@gmail.com", "ownerone@gmail.com", "a made-up phrase for tests"
    clock_offset = 0

    def clock():
        return time.time() + clock_offset

    def step_now():
        """Return the current step with at least 5 seconds of it left."""
        if time.time() % 30 > 25:
            time.sleep(30.2 - time.time() % 30)
        return int(time.time()) // 30

    def code(secret=None, ago=0):
        return credentials._authenticator_code(shown_secrets[-1] if secret is None else secret, step_now() - ago)

    def answer(source):
        """Give the next answer. A callable one is worked out when it is asked for."""
        value = next(source)
        return value() if callable(value) else value

    def enrol(answers, hidden, shown=None):
        answers, hidden, shown = iter(answers), iter(hidden), [] if shown is None else shown
        setup.enrol(engine, lambda _: answer(answers), lambda _: answer(hidden), shown.append, clock)
        assert next(answers, None) is None and next(hidden, None) is None
        return shown

    def command(*arguments, answers=(), hidden=()):
        """Run the command as the owner types it. Return its exit code and what it printed."""
        answers, hidden = iter(answers), iter(hidden)
        with monkeypatch.context() as typed:
            typed.setattr(sys, "argv", ["app.setup", *arguments])
            typed.setattr(sys.stdin, "isatty", lambda: True)
            typed.setattr(sys.stdout, "isatty", lambda: True)
            typed.setattr(setup, "just_fix_windows_console", lambda: None)
            typed.setattr("builtins.input", lambda _: answer(answers))
            typed.setattr(setup, "getpass", lambda _: answer(hidden))
            capsys.readouterr()
            result = setup.main()
        return result, *capsys.readouterr()

    def failures():
        return int(sql("SELECT count(*) FROM identity.auth_failure").stdout)

    def rows():
        return sql("""
            SELECT (SELECT count(*) FROM identity.account), (SELECT count(*) FROM identity.workspace),
                   (SELECT count(*) FROM identity.membership), (SELECT count(*) FROM identity.owner_setting),
                   (SELECT count(*) FROM identity.factor), (SELECT count(*) FROM policy.control),
                   (SELECT count(*) FROM runtime.audit_event), (SELECT count(*) FROM identity.setup_approval)
        """).stdout.strip()

    def start_again():
        """Remove the made-up owner and open setup. Return the new setup secret."""
        sql("TRUNCATE identity.account CASCADE; TRUNCATE identity.auth_failure, identity.setup_approval")
        for name in kept_secrets():
            secret_store.remove(name)
        return setup.new_setup_secret(engine)

    good_hash = credentials.hash_password(chosen)
    hashes = [credentials.hash_password(one) for one in credentials.new_recovery_codes()]

    def activate(setup_secret, on=None, **changes):
        """Call the routine with bound values, as the program does. Return how it was refused, or None."""
        values = {
            "proof": setup._proof(setup_secret), "login": login, "password_hash": good_hash, "reference": uuid4(),
            "step": changes["step"] if "step" in changes else step_now(), "recovery": hashes, "deadline": datetime.now(UTC) + timedelta(minutes=1), **changes,
        }
        try:
            setup._call(on or engine, "create_first_owner", *values.values())
        except DBAPIError as error:
            return error.orig.sqlstate, error.orig.diag.message_primary

    @contextmanager
    def locked(name):
        """Hold one of the two setup locks, so that a call for it waits."""
        lock = f"SELECT pg_advisory_xact_lock(hashtextextended('identity.{name}', 0)), pg_current_xact_id()"
        with held(client, admin_env, sql, lock):
            yield

    waiting = "wait_event_type = 'Lock' AND usename = 'pip_setup'"
    unapproved = ("28000", "The setup secret was used, replaced or has expired")
    late_qr, late_code = ("28000", "The QR has expired"), ("28000", "The authenticator code has expired")
    closed, few_codes = ("55000", "Setup is closed"), ("23514", "Ten recovery codes are needed")
    snapshot = ("25001", "Use a read committed transaction")
    nothing, approved, owner_only = "0|0|0|0|0|0|0|0", "0|0|0|0|0|0|0|1", "1|1|1|1|11|1|1|0"
    pool = ThreadPoolExecutor(8)
    try:
        # Bad starts create nothing. Only a wrong setup secret counts as a failed try.
        for answers, message in (
            (["owner+one@gmail.com"], "plain Gmail"), (["owner@tempmail.example"], "plain Gmail"),
            ([mailbox, "no"], "inbox"), ([mailbox, ""], "inbox"),
        ):
            with pytest.raises(setup.SetupRefused, match=message):
                enrol(answers, [])
        assert failures() == 0
        with pytest.raises(setup.SetupRefused, match="wrong or has expired"):
            enrol([mailbox, "yes"], ["no secret was made"])
        first, second = setup.new_setup_secret(engine), setup.new_setup_secret(engine)
        for wrong in (first, "", "BBBBB-BBBBB-BBBBB"):
            with pytest.raises(setup.SetupRefused, match="wrong or has expired"):
                enrol([mailbox, "yes"], [wrong])
        age_approval = "UPDATE identity.setup_approval SET created_at = created_at - interval '15 minutes'"
        sql(age_approval)
        with pytest.raises(setup.SetupRefused, match="wrong or has expired"):
            enrol([mailbox, "yes"], [second])
        # The sixth try is refused before its secret is read. A restart or another address does not help.
        assert failures() == 5
        engine.dispose()
        engine = create_database_engine(SETUP_ROLE)
        for address_used in (mailbox, "someone.else@gmail.com"):
            with pytest.raises(setup.SetupRefused, match="Too many"):
                enrol([address_used, "yes"], [])
        assert failures() == 5 and rows() == approved
        kept = sql("SELECT encode(login_key, 'hex') || encode(source_key, 'hex') FROM identity.auth_failure").stdout
        assert sha256(login.encode()).hexdigest() not in kept and login not in kept
        # The limit ends by itself. Tries made at the same moment cannot pass it together.
        sql("UPDATE identity.auth_failure SET created_at = created_at - interval '15 minutes'")
        tries = list(pool.map(lambda _: setup._call(engine, "reserve_attempt", b"l" * 32, b"s" * 32), range(8)))
        assert len([one for one in tries if one]) == 5 and failures() == 5
        for login_key, source_key, allowed in ((b"l", b"t", False), (b"m", b"s", False), (b"m", b"t", True)):
            assert bool(setup._call(engine, "reserve_attempt", login_key * 32, source_key * 32)) is allowed

        # The routine keeps its own rules for any caller of the setup login. A refusal keeps the approval.
        approval = start_again()
        # Without the journal of deletions nobody becomes the owner. After it has begun, the same approval works.
        assert activate(approval) == ("55000", "The journal of deletions has not begun") and rows() == approved
        journal.start(lambda wanted: setup._call(engine, "start_journal", wanted))
        now = datetime.now(UTC)
        for changes, refusal in (
            ({"recovery": hashes[:9]}, few_codes), ({"recovery": [*hashes[:9], hashes[0]]}, few_codes),
            ({"recovery": [*hashes, hashes[0]]}, few_codes), ({"recovery": []}, few_codes),
            ({"proof": b"another"}, unapproved), ({"proof": None}, unapproved),
            ({"proof": sha256(setup._proof(approval)).digest()}, unapproved),
            ({"deadline": None}, late_qr), ({"deadline": now - timedelta(seconds=1)}, late_qr),
            ({"deadline": now + timedelta(minutes=8)}, late_qr),
        ):
            assert activate(approval, **changes) == refusal, changes
        for steps in (-2, 1):  # Each step is worked out just before its call, so it cannot become a good one.
            assert activate(approval, step=step_now() + steps) == late_code
        assert activate(approval, step=None)[0] == "23514"
        older = engine.execution_options(isolation_level="REPEATABLE READ")
        assert activate(approval, on=older) == snapshot
        for routine, *values in (("open_setup", b"x"), ("secret_is_linked", uuid4()), ("reserve_attempt", b"x", b"x")):
            with pytest.raises(DBAPIError, match="Use a read committed transaction"):
                setup._call(older, routine, *values)
        assert_refused([*client, "-U", "pip_setup"], {**admin_env, "PGPASSWORD": password}, [(text, "42501") for text in (
            "SELECT * FROM identity.account", "SELECT * FROM identity.factor", "SELECT * FROM identity.auth_failure",
            "SELECT * FROM identity.setup_approval", "DELETE FROM identity.auth_failure",
            "UPDATE identity.setup_approval SET created_at = now()", "SET ROLE pip_identity",
        )])
        assert rows() == approved

        # A deadline that passes while the routine waits refuses the setup. The other two proofs are still good.
        for ages, changes, refusal in (
            (None, {"deadline": lambda: datetime.now(UTC) + timedelta(seconds=2)}, late_qr),
            (f"{age_approval} + interval '2 seconds'", {}, unapproved),
        ):
            approval = start_again()
            step = step_now()
            with locked("create_first_owner"):
                if ages:
                    sql(ages)
                call = pool.submit(activate, approval, step=step, **{name: value() for name, value in changes.items()})
                wait_for(sql, waiting)
                time.sleep(2.2)
            assert call.result(20) == refusal and rows() == approved
        approval, step = start_again(), int(time.time()) // 30 - 1
        with locked("create_first_owner"):
            call = pool.submit(activate, approval, step=step)
            wait_for(sql, waiting)
            time.sleep(max(0, (step + 2) * 30 - time.time() + 0.5))
        assert call.result(20) == late_code and rows() == approved

        # The approval ends after the program accepted it. No owner, factor or stored secret is left.
        for end_approval in (lambda: setup.new_setup_secret(engine), lambda: sql(age_approval)):
            approval = start_again()

            def code_after_the_end():
                end_approval()
                return code()

            with pytest.raises(DBAPIError) as refused:
                enrol([mailbox, "yes", code_after_the_end], [approval, chosen, chosen])
            assert (refused.value.orig.sqlstate, refused.value.orig.diag.message_primary) == unapproved
            assert rows() == approved and not kept_secrets()

        # The command itself makes a good setup secret, and an error shows only its fixed reason.
        start_again()
        result, printed, errors = command("secret")
        approval = printed.split(": ")[1].strip()
        assert (result, errors) == (0, "") and setup._call(engine, "setup_is_approved", setup._proof(approval))
        late = command(answers=[mailbox, "yes", code_after_the_end], hidden=[approval, chosen, chosen])
        assert late[0::2] == (1, f"The database stopped setup: {unapproved[1]}. Start again.\n")
        assert command("other")[0] == 1 and rows() == approved and not kept_secrets()
        with monkeypatch.context() as wrong:
            wrong.setenv("PIP_PHASE1_SETUP_PASSWORD", "wrong")
            assert command() == (1, "", "The database stopped setup: no database connection. Start again.\n")

        # Two people finish setup with one approval at the same moment. One owner and one secret remain.
        approval, together = start_again(), Barrier(2)
        people = ("first.person@gmail.com", "second.person@gmail.com")

        def finish_together(person):
            def last_answer():
                proof = code(secret_of[credentials.login_name(person)])
                together.wait(30)
                return proof

            try:
                enrol([person, "yes", last_answer, ""], [approval, chosen, chosen])
            except DBAPIError as error:
                return error.orig.sqlstate, error.orig.diag.message_primary

        assert sorted(pool.map(finish_together, people), key=str) == [closed, None] and rows() == owner_only
        reference = sql("SELECT secret_ref FROM identity.factor WHERE kind = 'totp'").stdout.strip()
        assert kept_secrets() == {f"authenticator/{reference}"}

        # The connection is lost at the end. The program asks about its own secret, never about any owner.
        call_routine = setup._call
        lost = DBAPIError("made-up", None, ConnectionError("made-up"))

        def lose_connection(before, lookup=True):
            def call(on, routine, *values):
                if routine == "create_first_owner":
                    before(on, routine, *values)
                    raise lost
                if routine == "secret_is_linked" and not lookup:
                    raise lost
                return call_routine(on, routine, *values)
            monkeypatch.setattr(setup, "_call", call)

        def finish(*last, shown=None):
            return enrol([mailbox, "yes", code, *last], [approval, chosen, chosen], shown)

        approval = start_again()
        lose_connection(call_routine)
        shown = finish("")
        assert len(shown[-2].splitlines()) == 10 and rows() == owner_only and len(kept_secrets()) == 1
        monkeypatch.setattr(setup, "_call", call_routine)
        for before in (lambda *_: None, lambda *_: activate_other()):
            approval = start_again()

            def activate_other():
                call_routine(engine, "create_first_owner", setup._proof(approval), "another@gmail.com", good_hash, uuid4(),
                             step_now(), hashes, datetime.now(UTC) + timedelta(minutes=1))

            lose_connection(before)
            with pytest.raises(DBAPIError):
                finish()
            assert not kept_secrets()
            monkeypatch.setattr(setup, "_call", call_routine)
        for before, linked in ((lambda *_: None, False), (call_routine, True)):
            approval = start_again()
            lose_connection(before, lookup=False)
            shown = []
            with pytest.raises(setup.SetupRefused, match="result is unknown"):
                finish("", shown=shown)
            assert len(kept_secrets()) == 1  # Kept, because it may belong to an owner. The codes are shown too.
            assert setup.UNKNOWN in shown[-3] and len(shown[-2].splitlines()) == 10 and shown[-1] == setup.CLEAR
            monkeypatch.setattr(setup, "_call", call_routine)
            assert (rows() == owner_only) is linked
        # The question waits for a setup that is still being committed.
        approval, reference = start_again(), uuid4()
        with engine.connect() as unfinished:
            unfinished.exec_driver_sql(
                "SELECT identity.create_first_owner(%s, %s, %s, %s, %s, %s, %s)",
                (setup._proof(approval), login, good_hash, reference, step_now(), hashes,
                 datetime.now(UTC) + timedelta(minutes=1)),
            )
            question = pool.submit(setup._call, engine, "secret_is_linked", reference)
            wait_for(sql, waiting)
            unfinished.commit()
        assert question.result(20) is True and setup._call(engine, "secret_is_linked", uuid4()) is False

        # The recovery codes are on screen before any clean-up, so a failure there cannot hide them.
        approval, shown = start_again(), []

        def fail_after_success(on, routine, *values):
            if routine == "clear_attempt" and rows() != approved:
                raise ConnectionError("made-up failure")
            return call_routine(on, routine, *values)

        monkeypatch.setattr(setup, "_call", fail_after_success)
        with pytest.raises(ConnectionError):
            finish("", shown=shown)
        monkeypatch.setattr(setup, "_call", call_routine)
        assert len(shown[-2].splitlines()) == 10 and rows() == owner_only

        # A value that the tables refuse stops the normal flow and stays out of the error and the log.
        approval = start_again()
        with monkeypatch.context() as broken:
            broken.setattr(credentials, "hash_password", lambda text: f"$argon2id$ unusable {text}")
            with pytest.raises(DBAPIError) as refused:
                finish()
        assert refused.value.orig.sqlstate == "23514" and rows() == approved and not kept_secrets()
        assert not any(private in str(refused.value) for private in (chosen, "$argon2id$", login))

        # The whole flow, with the mistakes a person can make.
        reserve = setup._reserve

        def wait_past_the_qr():
            """Let counting the next try take longer than the QR lasts."""
            def slow(*values):
                nonlocal clock_offset
                attempt = reserve(*values)
                clock_offset = setup.QR_SECONDS + 1
                return attempt
            monkeypatch.setattr(setup, "_reserve", slow)
            return code()

        def after_the_wait():
            nonlocal clock_offset
            monkeypatch.setattr(setup, "_reserve", reserve)
            clock_offset = 0
            return "N"

        approval = start_again()
        shown_secrets.clear()
        shown = enrol(
            [mailbox, "YES", "n", lambda: code(shown_secrets[0]), lambda: code(ago=2), lambda: code(ago=-1),
             wait_past_the_qr, after_the_wait, code, ""],
            [approval.lower(), chosen, "another phrase", "passwordpassword", "passwordpassword", chosen, chosen],
        )
        assert len(set(shown_secrets)) == 4
        text = "\n".join(shown)
        codes = shown[-2].splitlines()
        assert len(codes) == 10 and all(text.count(one) == 1 for one in codes)
        assert shown[-3].startswith(setup.CLEAR) and shown[-1].startswith(setup.CLEAR)
        assert "differ" in text and "common passwords" in text and text.count("That code is not right") == 3
        assert "That QR has expired" in text and chosen not in text and approval not in text
        assert rows() == owner_only
        # The journal of deletions began with the first setup, and the database knows it.
        begun = sql("SELECT id FROM privacy.journal").stdout.strip()
        assert journal.latest() == journal.zero(begun)
        owner = sql("""
            SELECT login, a.state, w.finance_home, m.role, stopped, stock_cap_inr, actor_kind, use_case, actor_ref IS NULL,
                   last_step BETWEEN extract(epoch FROM now()) / 30 - 2 AND extract(epoch FROM now()) / 30, secret_ref
            FROM identity.account AS a JOIN identity.workspace AS w ON w.owner_id = a.id
            JOIN identity.membership AS m ON m.workspace_id = w.id AND m.principal_id = a.id
            JOIN identity.owner_setting AS s ON s.workspace_id = w.id JOIN policy.control AS c ON c.workspace_id = w.id
            JOIN runtime.audit_event AS e ON e.workspace_id = w.id JOIN identity.factor AS f ON f.account_id = a.id
            WHERE f.kind = 'totp'
        """).stdout.strip().split("|")
        assert owner[:-1] == [login, "active", "t", "owner", "t", "3000.00", "operator", "identity.first_owner", "t", "t"]
        assert kept_secrets() == {f"authenticator/{owner[-1]}"}
        assert stored(f"authenticator/{owner[-1]}") == shown_secrets[-1]
        verify = credentials._hasher.verify
        assert verify(sql("SELECT password_hash FROM identity.account").stdout.strip(), chosen)
        kept = sql("SELECT recovery_hash FROM identity.factor WHERE kind = 'recovery_code'").stdout.split()
        assert verify(kept[0], credentials.plain_recovery_code(codes[0]))
        assert failures() == 3  # The three wrong codes. The late one and the right one clear their own try.

        # Setup stays closed, also when the owner is disabled.
        sql("UPDATE identity.account SET state = 'disabled'")
        with pytest.raises(setup.SetupRefused, match="closed"):
            enrol([], [])
        for arguments in ((), ("secret",)):
            assert command(*arguments) == (1, "", f"{setup.CLOSED}\n")
        assert activate(approval) == closed and rows() == owner_only

        # Every call above that carried a private value came through here. None of them is in the server log.
        log = (tmp_path / "postgres.log").read_text(encoding="utf-8", errors="replace")
        assert all(reason in log for reason in ("Setup is closed", "The QR has expired", "violates check constraint"))
        private = ["gmail", "$argon2id$", chosen, approval, credentials.plain_recovery_code(approval), *codes]
        private += [credentials.plain_recovery_code(one) for one in codes]
        private += [form for secret in shown_secrets for form in (b32encode(secret).decode(), secret.hex())]
        assert [one for one in private if one.lower() in log.lower()] == []
    finally:
        pool.shutdown()
        engine.dispose()
        for name in saved:
            secret_store.remove(name)
