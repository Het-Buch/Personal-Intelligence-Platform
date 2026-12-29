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


@pytest.mark.parametrize("cluster", [PATCHED_BIN], indirect=True)
def test_identity_sign_in_and_permission_tables(cluster):
    _, _, migration_env, client, admin_env = cluster
    run(sys.executable, "-m", "alembic", "upgrade", "head", env=migration_env)

    def sql(statement, *, check=True):
        return run(*client, "-v", "VERBOSITY=verbose", "-c", statement, env=admin_env, check=check)

    # Owner, forced row security, policy count, then any access for the two login roles or PUBLIC.
    tables = sql("""
        SELECT c.oid::regclass, pg_get_userbyid(relowner), relrowsecurity AND relforcerowsecurity,
               (SELECT count(*) FROM pg_policy WHERE polrelid = c.oid),
               has_table_privilege('pip_api', c.oid, 'SELECT, INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER')
               OR has_table_privilege('pip_migrator', c.oid, 'SELECT, INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER')
        FROM pg_class AS c WHERE relkind = 'r' AND relnamespace IN ('identity'::regnamespace, 'policy'::regnamespace)
        ORDER BY 1::text
    """).stdout.splitlines()
    names = ["account", "challenge", "factor", "membership", "owner_setting", "session", "workspace"]
    names = [f"identity.{name}" for name in names] + ["policy.control", 'policy."grant"']
    assert sorted(tables) == sorted(f"{name}|pip_schema_owner|t|0|f" for name in names)
    routines = sql("""
        SELECT bool_or(has_function_privilege('pip_api', oid, 'EXECUTE')),
               has_schema_privilege('pip_api', 'policy', 'USAGE')
        FROM pg_proc WHERE pronamespace IN ('identity'::regnamespace, 'policy'::regnamespace)
    """)
    assert routines.stdout.strip() == "f|f"

    def uid(number):
        return f"'00000000-0000-4000-8000-{number:012}'"

    one, two, home, side, other = (uid(number) for number in (1, 2, 11, 12, 21))
    member, side_member, other_member = uid(31), uid(32), uid(33)
    old, current, late = uid(51), uid(52), uid(53)
    good_hash = "'$argon2id$v=19$m=65536,t=3,p=1$bQHtEPEqGMHjJiQyFW2GTw$ztEcMhKqwWt2xjNeylbX1Kd/VogrWKrkG+lOLSX7YYQ'"
    digest = "sha256(gen_random_uuid()::text::bytea)"

    def insert(table, **values):
        columns = ", ".join(values)
        return f"INSERT INTO {table} ({columns}) VALUES ({', '.join(map(str, values.values()))})"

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
        (grant(principal_id=one), unique),
        (grant(service_key="'price_reader'"), unique),
        (grant(), check),
        (grant(principal_id=one, service_key="'price_reader'", revision=3), check),
        (grant(service_key="'Price reader'"), check),
        (grant(principal_id=one, revision=3, purpose="''"), check),
        (grant(principal_id=one, revision=3, target_kind="'a b'"), check),
        (grant(principal_id=one, revision=3, expires_at="now()"), check),
    )
    # One client runs them all. Each prints the error code of its last statement.
    script = "".join(
        f"BEGIN;\n{statement};\n\\echo code :SQLSTATE\nROLLBACK;\n" for statement, _ in refusals
    )
    tried = run(*client, "-q", input_text="\\set ON_ERROR_STOP off\n" + script, env=admin_env)
    codes = [line.removeprefix("code ") for line in tried.stdout.splitlines() if line.startswith("code ")]
    assert list(zip(codes, refusals, strict=True)) == [(code, (text, code)) for text, code in refusals], tried.stderr

    @contextmanager
    def held(statement):
        """Leave the statement in an open transaction, then roll it back."""
        with subprocess.Popen([*client, "-q"], cwd=ROOT, env=admin_env, text=True, stdin=subprocess.PIPE,
                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) as holder:
            holder.stdin.write(f"BEGIN;\n{statement};\n")
            holder.stdin.flush()
            wait_for("state = 'idle in transaction' AND backend_xid IS NOT NULL")
            yield
            holder.stdin.close()

    def wait_for(state):
        deadline = time.monotonic() + 10
        while sql(f"SELECT count(*) FROM pg_stat_activity WHERE {state}").stdout.strip() != "1":
            assert time.monotonic() < deadline, f"No client reached: {state}"

    # Issuing a session and revoking its membership wait for each other.
    issue_other = session(account_id=two, membership_id=other_member)
    revoke_other = change("identity.membership", f"{revoke} WHERE id = {other_member}")
    for first, second in ((issue_other, revoke_other), (revoke_other, issue_other)):
        with held(first):
            blocked = sql(f"SET lock_timeout = '300ms'; {second}", check=False)
        assert blocked.returncode != 0 and "55P03" in blocked.stderr, blocked.stderr

    # A client that starts in time but waits for the row until after the deadline is refused.
    sql(challenge(id=late, expires_at="now() + interval '3 seconds'"))
    consume = change("identity.challenge", f"consumed_at = now() WHERE id = {late}")
    with held(f"SELECT FROM identity.challenge WHERE id = {late} FOR UPDATE"):
        waiting = subprocess.Popen([*client, "-v", "VERBOSITY=verbose", "-c", consume], cwd=ROOT, env=admin_env,
                                   text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        wait_for("wait_event_type = 'Lock'")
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
    bare = sql("""
        SELECT conrelid::regclass, conname FROM pg_constraint AS k
        WHERE contype = 'f' AND connamespace IN ('identity'::regnamespace, 'policy'::regnamespace)
          AND NOT EXISTS (
              SELECT 1 FROM pg_index AS i WHERE i.indrelid = k.conrelid
              AND (i.indpred IS NULL OR pg_get_expr(i.indpred, i.indrelid) = '(principal_id IS NOT NULL)')
              AND (i.indkey::int2[])[0] = ANY (k.conkey)
          )
    """)
    assert bare.stdout.strip() == ""
