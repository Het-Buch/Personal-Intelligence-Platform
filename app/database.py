from ctypes.util import dllist, find_library
from functools import cache
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[1]
MIN_SERVER_VERSION = 170012
LOCAL_HOST = "127.0.0.1"
SYNTHETIC_DATABASE = "pip_phase1_synthetic"
API_ROLE = "pip_api"
MIGRATION_ROLE = "pip_migrator"
SETUP_ROLE = "pip_setup"
SIGN_IN_ROLE = "pip_sign_in"
WORKER_ROLE = "pip_worker"
BACKUP_ROLE = "pip_backup"  # It may read everything, so create_database_engine() never opens it.
PASSWORD_KEYS = {
    API_ROLE: "PIP_PHASE1_DB_PASSWORD",
    MIGRATION_ROLE: "PIP_PHASE1_MIGRATION_PASSWORD",
    SETUP_ROLE: "PIP_PHASE1_SETUP_PASSWORD",
    SIGN_IN_ROLE: "PIP_PHASE1_SIGN_IN_PASSWORD",
    WORKER_ROLE: "PIP_PHASE1_WORKER_PASSWORD",
}
SCHEMA_OWNER = "pip_schema_owner"
SCOPE_BINDER = "pip_scope_binder"
IDENTITY_OWNER = "pip_identity"
JOB_CLAIMER = "pip_job_claimer"
SCHEDULE_DISPATCHER = "pip_schedule_dispatcher"
RECORD_CLEANER = "pip_record_cleaner"
FIXED_ROLES = [SCHEMA_OWNER, SCOPE_BINDER, IDENTITY_OWNER, JOB_CLAIMER, SCHEDULE_DISPATCHER, RECORD_CLEANER]
LOGIN_ROLES = [API_ROLE, SIGN_IN_ROLE, WORKER_ROLE, SETUP_ROLE, MIGRATION_ROLE, BACKUP_ROLE]
# A new server starts with these. No login is open until the operator gives it a password.
ROLE_SCRIPT = "".join(f"CREATE ROLE {role} NOLOGIN; " for role in LOGIN_ROLES + FIXED_ROLES) + (
    f"ALTER ROLE {BACKUP_ROLE} BYPASSRLS; REVOKE CONNECT ON DATABASE postgres, template1 FROM PUBLIC; "
    f"GRANT {', '.join(FIXED_ROLES)} TO {MIGRATION_ROLE} WITH INHERIT FALSE, SET TRUE;")
TEST_PORTS = {3000, 5000, 8000, 8080, 5432}


class DatabasePolicyError(RuntimeError):
    """The database connection does not meet the local startup policy."""


class DatabaseVersionError(DatabasePolicyError):
    """The connected PostgreSQL server is outside the qualified series."""


def require_server_version(version: int) -> None:
    if not MIN_SERVER_VERSION <= version < 180000:
        raise DatabaseVersionError(
            f"PostgreSQL 17.12 or newer in the 17 series is required. "
            f"Connected server_version_num: {version}."
        )


@cache
def pinned(tool: str, relative: str) -> Path:
    """Return a file of a pinned tool in the workspace, after a check of its content."""
    pin = json.loads((ROOT / "tools/phase1-runtime.json").read_text(encoding="utf-8"))[tool]
    path = ROOT / ".work/phase1-runtime" / f"{tool}-{pin['version']}" / relative
    if not path.is_file():
        raise RuntimeError(f"Run tools/bootstrap-phase1.ps1 to provision the checked {path.name}.")
    with path.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != pin["files"][relative].lower():
            raise RuntimeError(f"The hash of the workspace {path.name} does not match its runtime pin.")
    return path


def command(tool: str, relative: str, *arguments, **settings) -> dict:
    """Say how to start a pinned program. It gets only the settings named here, because ours hold passwords."""
    windows = {name: os.environ[name] for name in ("SYSTEMROOT", "COMSPEC")}  # initdb starts its helpers in a shell.
    return {"args": [pinned(tool, relative), *arguments], "env": {**windows, **settings}}


@cache
def load_driver():
    """Load the checked workspace client in a fresh process before database work."""
    if "psycopg" in sys.modules:
        raise RuntimeError("Psycopg was loaded before the workspace libpq check.")

    library = pinned("postgresql", "pgsql/bin/libpq.dll")
    version = json.loads((ROOT / "tools/phase1-runtime.json").read_text(encoding="utf-8"))["postgresql"]["version_num"]

    previous_path = os.environ.get("PATH")
    previous_impl = os.environ.get("PSYCOPG_IMPL")
    os.environ["PATH"] = str(library.parent)
    os.environ["PSYCOPG_IMPL"] = "python"
    try:
        with os.add_dll_directory(library.parent):
            located = find_library("libpq.dll")
            if not located or Path(located).resolve() != library.resolve():
                raise RuntimeError("Psycopg did not resolve the pinned workspace libpq.")
            import psycopg
    finally:
        for key, value in (("PATH", previous_path), ("PSYCOPG_IMPL", previous_impl)):
            if value is None:
                del os.environ[key]
            else:
                os.environ[key] = value

    loaded_paths = {
        Path(name).resolve() for name in dllist() if Path(name).name.lower() == "libpq.dll"
    }
    if (
        loaded_paths != {library.resolve()}
        or psycopg.pq.__impl__ != "python"
        or psycopg.pq.version() != version
    ):
        raise RuntimeError("Psycopg loaded an unqualified implementation or libpq version.")
    return psycopg, library


def driver_summary() -> str:
    driver, library = load_driver()
    pq = driver.pq
    version = pq.version()
    return (
        f"Psycopg {pq.__impl__}, libpq {version // 10000}.{version % 10000} "
        f"from {library.relative_to(ROOT).as_posix()}"
    )


def create_database_engine(role: str = API_ROLE, *, keep: int = 0):
    """Open checked synthetic connections. Each login has its own credential.

    With keep, that many stay open between uses, because Windows needs long to start a server process for each one.
    The version and the rights are checked again before every use, so a kept connection is never trusted for longer.
    """
    from sqlalchemy import create_engine, event
    from sqlalchemy.exc import DisconnectionError
    from sqlalchemy.pool import NullPool, QueuePool

    driver, _ = load_driver()
    port = int(os.environ.get("PIP_PHASE1_DB_PORT", "8080"))
    if port not in TEST_PORTS:
        raise ValueError("Use a permitted local PostgreSQL test port.")
    password_key = PASSWORD_KEYS[role]
    password = os.environ.get(password_key)
    if not password:
        raise ValueError(f"Set {password_key} for the disposable local database.")

    def check(connection):
        require_server_version(connection.info.server_version)
        connection.execute("SET LOCAL statement_timeout = '2s'")
        verdict = connection.execute(
            """
            SELECT current_user = %s AND session_user = %s
            AND NOT EXISTS (
                SELECT 1
                FROM pg_catalog.pg_roles
                WHERE (rolsuper OR rolbypassrls) AND
                      (rolname = session_user OR pg_catalog.pg_has_role(session_user, oid, 'MEMBER'))
            )
            AND NOT EXISTS (
                SELECT 1 FROM pg_catalog.pg_roles AS fixed
                WHERE fixed.rolname = ANY (%s)
                  AND (fixed.rolcanlogin OR fixed.rolsuper OR fixed.rolbypassrls OR fixed.rolcreaterole
                       OR EXISTS (
                           SELECT 1 FROM pg_catalog.pg_auth_members AS member WHERE member.member = fixed.oid
                       ))
            )
            AND (%s OR EXISTS (
                SELECT 1
                FROM pg_catalog.pg_roles AS login
                WHERE login.rolname = session_user AND login.rolcanlogin
                  AND NOT (login.rolcreaterole OR login.rolcreatedb OR login.rolreplication)
                  AND NOT EXISTS (
                      SELECT 1 FROM pg_catalog.pg_auth_members AS member
                      WHERE member.member = login.oid
                  )
            ))
            """,
            (role, role, FIXED_ROLES, role == MIGRATION_ROLE),
        ).fetchone()
        if verdict != (True,):
            raise DatabasePolicyError("Database login failed its restricted role check.")
        connection.rollback()

    def connect():
        connection = driver.connect(
            host=LOCAL_HOST,
            hostaddr=LOCAL_HOST,
            port=port,
            dbname=SYNTHETIC_DATABASE,
            user=role,
            password=password,
            connect_timeout=20,  # On a busy laptop Windows can need more than 5 seconds to start a server process.
            sslmode="disable",
            gssencmode="disable",
            options="-c row_security=on",
        )
        try:
            check(connection)
        except BaseException:
            connection.close()
            raise
        return connection

    pool = {"poolclass": NullPool}
    if keep:  # A request that finds all of them busy gets its answer after five seconds.
        pool = {"poolclass": QueuePool, "pool_size": keep, "max_overflow": keep, "pool_timeout": 5}
    engine = create_engine("postgresql+psycopg://", creator=connect, hide_parameters=True, **pool)
    if keep:
        @event.listens_for(engine, "checkout")
        def check_again(connection, *_):
            try:
                check(connection)
            except driver.OperationalError:
                if not connection.closed:
                    raise
                raise DisconnectionError from None  # The server has ended it. The pool opens a new one.
    return engine
