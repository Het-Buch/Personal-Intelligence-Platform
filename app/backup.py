"""Make a sealed backup, or open one in a closed new server. The owner runs this. The app and the runner never do.

A backup never lies readable on the disk. Only the owner's private key opens it.
"""

from contextlib import contextmanager
from datetime import UTC, datetime
from hashlib import file_digest, sha256
import json
import os
from getpass import getpass
from pathlib import Path
import re
import secrets
import shutil
import subprocess  # nosec B404
import sys
from uuid import uuid4

from app import journal, secret_store
from app.database import (
    BACKUP_ROLE, LOCAL_HOST, ROLE_SCRIPT, SYNTHETIC_DATABASE, TEST_PORTS, command, load_driver, require_server_version)
from app.error_log import private_folder, trace
from app.runner import NEWEST_BACKUP


BIN = "pgsql/bin"
OPERATOR = "pip_operator"  # The administrator of a restored server.
ID, DIGEST = "[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", '"[0-9a-f]{64}"'
TRUSTED = "backup/{}"  # The digest of each kept manifest. Anyone with the public key could seal a false one.
# Every owner, right, rule, trigger and routine, in one order. A restore must give the same text.
RULES = """
    WITH ours AS (
        SELECT oid, nspname FROM pg_namespace WHERE nspname !~ '^pg_' AND nspname <> 'information_schema'
    ), line AS (
        SELECT concat_ws('|', 'database', d.datdba::regrole, d.encoding, d.datlocprovider, d.datcollate, d.datctype,
                         d.datlocale, d.daticurules, a.grantee::regrole, a.privilege_type) AS said
        FROM pg_database AS d, aclexplode(COALESCE(d.datacl, acldefault('d', d.datdba))) AS a
        WHERE d.datname = current_database()
        UNION ALL
        SELECT concat_ws('|', 'relation', n.nspname, c.relname, c.relkind, c.relowner::regrole, c.relrowsecurity,
                         c.relforcerowsecurity)
        FROM pg_class AS c JOIN ours AS n ON n.oid = c.relnamespace WHERE c.relkind IN ('r', 'S', 'v')
        UNION ALL
        SELECT concat_ws('|', 'right', n.nspname, c.relname, a.grantee::regrole, a.privilege_type, a.is_grantable)
        FROM pg_class AS c JOIN ours AS n ON n.oid = c.relnamespace,
            aclexplode(COALESCE(c.relacl, acldefault(CASE c.relkind WHEN 'S' THEN 's'::"char" ELSE 'r' END,
                                                     c.relowner))) AS a
        WHERE c.relkind IN ('r', 'S', 'v')
        UNION ALL
        SELECT concat_ws('|', 'column', n.nspname, c.relname, t.attname, format_type(t.atttypid, t.atttypmod),
                         t.attnotnull, a.grantee::regrole, a.privilege_type)
        FROM pg_class AS c JOIN ours AS n ON n.oid = c.relnamespace JOIN pg_attribute AS t ON t.attrelid = c.oid
            LEFT JOIN LATERAL aclexplode(t.attacl) AS a ON true
        WHERE c.relkind = 'r' AND t.attnum > 0 AND NOT t.attisdropped
        UNION ALL
        SELECT concat_ws('|', 'default', d.adrelid::regclass, d.adnum, pg_get_expr(d.adbin, d.adrelid))
        FROM pg_attrdef AS d JOIN pg_class AS c ON c.oid = d.adrelid JOIN ours AS n ON n.oid = c.relnamespace
        UNION ALL
        SELECT concat_ws('|', 'schema', n.nspname, s.nspowner::regrole, a.grantee::regrole, a.privilege_type)
        FROM ours AS n JOIN pg_namespace AS s ON s.oid = n.oid,
            aclexplode(COALESCE(s.nspacl, acldefault('n', s.nspowner))) AS a
        UNION ALL
        SELECT concat_ws('|', 'policy', schemaname, tablename, policyname, permissive, roles, cmd, qual, with_check)
        FROM pg_policies WHERE schemaname IN (SELECT nspname FROM ours)
        UNION ALL
        -- After a restore PostgreSQL writes a OR b OR c with fewer brackets. This form has only those with a meaning.
        SELECT concat_ws('|', 'trigger', n.nspname, c.relname, pg_get_triggerdef(t.oid, true), t.tgenabled)
        FROM pg_trigger AS t JOIN pg_class AS c ON c.oid = t.tgrelid JOIN ours AS n ON n.oid = c.relnamespace
        WHERE NOT t.tgisinternal
        UNION ALL
        SELECT concat_ws('|', 'constraint', n.nspname, c.conname, c.conrelid::regclass, pg_get_constraintdef(c.oid))
        FROM pg_constraint AS c JOIN ours AS n ON n.oid = c.connamespace
        UNION ALL
        SELECT concat_ws('|', 'index', schemaname, tablename, indexdef) FROM pg_indexes
        WHERE schemaname IN (SELECT nspname FROM ours)
        UNION ALL
        SELECT concat_ws('|', 'routine', p.oid::regprocedure, p.proowner::regrole, pg_get_functiondef(p.oid),
                         a.grantee::regrole, a.privilege_type)
        FROM pg_proc AS p JOIN ours AS n ON n.oid = p.pronamespace,
            aclexplode(COALESCE(p.proacl, acldefault('f', p.proowner))) AS a
    )
    SELECT encode(sha256(convert_to(string_agg(said, E'\\n' ORDER BY said COLLATE "C"), 'UTF8')), 'hex') FROM line
"""


class BackupError(RuntimeError):
    """This backup was not made, or it cannot be trusted. The text holds no private value."""


def connect(port: int, database: str, user: str, password: str, options: str = ""):
    driver, _ = load_driver()
    connection = driver.connect(
        host=LOCAL_HOST, port=port, dbname=database, user=user, password=password, connect_timeout=20,
        sslmode="disable", gssencmode="disable", options=options)
    require_server_version(connection.info.server_version)
    return connection


def describe(connection) -> dict:
    """Say what a restore has to match."""
    tables = connection.execute("""
        SELECT format('%I.%I', schemaname, tablename) FROM pg_tables
        WHERE schemaname !~ '^pg_' AND schemaname <> 'information_schema' ORDER BY 1
    """).fetchall()
    return {
        "journal": connection.execute("SELECT min(id::text) FROM privacy.journal").fetchone()[0],
        "revision": connection.execute("SELECT version_num FROM public.alembic_version").fetchone()[0],
        "counts": {name: connection.execute(f"SELECT count(*) FROM {name}").fetchone()[0]  # nosec B608
                   for name, in tables},
        "rules": connection.execute(RULES).fetchone()[0],
        "deletion": connection.execute("""
            SELECT (SELECT jsonb_build_object('journal', r.journal_id, 'number', r.journal_seq, 'digest', r.digest)
                    FROM privacy.deletion_record AS r JOIN privacy.request AS q ON q.id = r.request_id
                    WHERE q.state <> 'pending' ORDER BY r.journal_seq DESC LIMIT 1)
        """).fetchone()[0],
    }


def _sealed(folder: Path, name: str, recipient: str, source) -> str:
    """Seal what source(stdout) writes. The name appears at once, with all of it. Return its digest."""
    draft, final = folder / f"{uuid4()}.draft", folder / name
    try:
        with draft.open("xb") as file:
            sealing = subprocess.Popen(**command("age", "age/age.exe", "-r", recipient), stdin=subprocess.PIPE,
                                       stdout=file, stderr=subprocess.DEVNULL)  # nosec B603
            try:
                source(sealing.stdin)
                sealing.stdin.close()
                if sealing.wait(60):
                    raise BackupError("The backup could not be sealed.")
            finally:
                sealing.kill()
                sealing.wait()
            os.fsync(file.fileno())
        digest = _digest(draft)
        os.link(draft, final)
        return digest
    finally:
        draft.unlink(missing_ok=True)


def make(folder: Path, recipient: str) -> Path:
    """Write the dump and its manifest. The manifest counts only once its digest is trusted, so that comes last."""
    if not journal.RECIPIENT.fullmatch(recipient):
        raise BackupError("Use the public key of the owner.")
    private_folder(folder, "*.age")
    at = datetime.now(UTC)
    name = f"{at:%Y%m%dT%H%M%SZ}-{uuid4()}"
    port, password = int(os.environ.get("PIP_PHASE1_DB_PORT", "8080")), os.environ["PIP_PHASE1_BACKUP_PASSWORD"]
    # One fixed view for the counts and the dump, with the login that can change nothing.
    with connect(port, SYNTHETIC_DATABASE, BACKUP_ROLE, password, "-c default_transaction_read_only=on "
                  "-c default_transaction_isolation=repeatable\\ read -c row_security=off") as connection:
        snapshot = connection.execute("SELECT pg_export_snapshot()").fetchone()[0]
        said = describe(connection)
        journal.publish()  # It refuses a journal with a gap, as a restore would.
        newest, deletion = journal.latest(), said["deletion"]
        if newest["journal"] != said["journal"]:
            raise BackupError("The journal on this laptop is not the one of this database.")
        if deletion and deletion["number"] >= newest["number"] and deletion != newest:
            raise BackupError("The newest deletion of the database is not in the journal.")

        def dump(out):
            made = subprocess.run(
                **command("postgresql", f"{BIN}/pg_dump.exe", "-h", LOCAL_HOST, "-p", str(port), "-U", BACKUP_ROLE,
                          "-w", "-Fc", f"--snapshot={snapshot}", SYNTHETIC_DATABASE, PGPASSWORD=password),
                stdout=out, stderr=subprocess.DEVNULL)  # nosec B603
            if made.returncode:
                raise BackupError("The database could not be read completely.")

        said |= {"format": 2, "made_at": at.isoformat(), "dump": _sealed(folder, f"{name}.dump.age", recipient, dump)}
    text = journal.text_of(said)
    digest = _sealed(folder, f"{name}.manifest.age", recipient, lambda out: out.write(text))
    journal.publish()  # Once more, because the dump can take long.
    journal.copy_out(f"{name}.json", {"backup": name, "digest": digest})
    secret_store.save(TRUSTED.format(name), digest.encode())
    secret_store.save(NEWEST_BACKUP, at.isoformat().encode())
    return folder / f"{name}.manifest.age"


def _digest(path: Path) -> str:
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def _read_manifest(manifest: Path, key_file: Path) -> dict:
    """Prove where the manifest comes from before anything in it is used."""
    name = manifest.name.removesuffix(".manifest.age")
    try:
        trusted = secret_store.load(TRUSTED.format(name)).decode()
    except LookupError:
        raise BackupError("No trusted digest is known for this backup.") from None
    sealed = manifest.read_bytes()  # Read once, so that what is checked is what is opened.
    if sha256(sealed).hexdigest() != trusted:
        raise BackupError("This manifest is not the one that was made.")
    opened = subprocess.run(**command("age", "age/age.exe", "-d", "-i", key_file), input=sealed,
                            capture_output=True, timeout=60)  # nosec B603
    if opened.returncode:
        raise BackupError("This key does not open the backup.")
    said = json.loads(opened.stdout)
    if said["format"] != 2:
        raise BackupError("This program does not know the format of the backup.")
    return said


def _load(dump: Path, key_file: Path, port: int, password: str) -> None:
    """Open the dump straight into the new server."""
    with subprocess.Popen(**command("age", "age/age.exe", "-d", "-i", key_file, dump), stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as opening:  # nosec B603
        loaded = subprocess.run(
            **command("postgresql", f"{BIN}/pg_restore.exe", "-h", LOCAL_HOST, "-p", str(port), "-U", OPERATOR, "-w",
                      "-C", "-d", "postgres", "--exit-on-error", PGPASSWORD=password),
            stdin=opening.stdout, stderr=subprocess.DEVNULL)  # nosec B603
        opening.stdout.close()
    if loaded.returncode or opening.returncode:
        raise BackupError("The dump could not be loaded completely.")


@contextmanager
def server(folder: Path, port: int):
    """Run the restored server on this laptop only, and stop it at the end."""
    data = folder / "data"

    def control(*arguments):
        subprocess.run(**command("postgresql", f"{BIN}/pg_ctl.exe", *arguments, "-D", data, "-w", "-t", "60"),
                       check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)  # nosec B603

    try:
        control("start", "-l", folder / "server.log", "-o", f"-h {LOCAL_HOST} -p {port}")
        yield
    finally:
        if (data / "postmaster.pid").exists():
            control("stop", "-m", "fast")


@contextmanager
def restored(manifest: Path, key_file: Path, folder: Path, port: int, password: str):
    """Load a backup into a new server in a new folder, compare it, and give its administrator's connection.

    No login of the app is open there, so nothing can run on it before every check has passed.
    """
    if port not in TEST_PORTS:
        raise BackupError("Use a permitted local port.")
    said = _read_manifest(manifest, key_file)
    try:
        folder.mkdir(mode=0o700, parents=True)  # Whoever makes it owns all of it. So nobody else's files go below.
    except FileExistsError:
        raise BackupError("Name a folder that does not exist yet.") from None
    try:
        private_folder(folder, "*")
        dump = folder / "dump.age"  # This copy is checked and loaded, whatever happens to the original.
        shutil.copyfile(manifest.with_name(manifest.name.replace(".manifest.", ".dump.")), dump)
        if _digest(dump) != said["dump"]:
            raise BackupError("The dump does not belong to this manifest.")
        with _filled(dump, key_file, folder, port, password, said) as connection:
            yield connection, said
    except BaseException:
        # What was refused holds readable rows, also deleted ones. None of it may stay.
        shutil.rmtree(folder, ignore_errors=True)
        if folder.exists():
            raise BackupError(f"Delete {folder} by hand. It holds records of a restore that was refused.") from None
        raise


@contextmanager
def _filled(dump: Path, key_file: Path, folder: Path, port: int, password: str, said: dict):
    secret, first = folder / "password", secrets.token_hex(32)
    try:
        secret.write_text(first, encoding="ascii")  # It can outlive a loss of power, so it is not the real one.
        subprocess.run(**command("postgresql", f"{BIN}/initdb.exe", "-D", folder / "data", "-U", OPERATOR,
                                 "--encoding=UTF8", "--locale=C", "--auth=scram-sha-256", f"--pwfile={secret}"),
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # nosec B603
    finally:
        secret.unlink(missing_ok=True)

    with server(folder, port):
        with connect(port, "postgres", OPERATOR, first) as connection:
            hashed = connection.pgconn.encrypt_password(password.encode(), OPERATOR.encode(), b"scram-sha-256").decode()
            connection.execute(f"ALTER ROLE {OPERATOR} PASSWORD '{hashed}'")
            connection.execute(ROLE_SCRIPT)
        _load(dump, key_file, port, password)
        dump.unlink()
        with connect(port, SYNTHETIC_DATABASE, OPERATOR, password) as connection:
            found = describe(connection)
            for name in ("journal", "revision", "counts", "rules", "deletion"):
                if found[name] != said[name]:
                    raise BackupError(f"The restored {name} differ from the backup.")
            connection.commit()
            yield connection


def _journal(key_file: Path, said: dict) -> list[dict]:
    """Open the whole journal. It has to end at its checkpoint and hold the newest deletion of the backup."""
    trusted, newest = journal.latest(), said["deletion"]
    if trusted and trusted["journal"] != said["journal"]:
        raise BackupError("The backup belongs to another journal.")
    try:
        entries = journal.read(key_file, trusted)
    except journal.JournalError as error:
        raise BackupError(f"The journal proves nothing: {error}") from None
    if newest and not any((one["journal"], one["number"], journal.digest(one)) == (
            newest["journal"], newest["number"], newest["digest"]) for one in entries):
        raise BackupError("The newest deletion of the backup is not in the journal.")
    return entries


def _replay(connection, entries: list[dict]) -> None:
    """Carry out every deletion of the journal again. One that is already done changes nothing."""
    for one in entries:
        values = {**one, "digest": journal.digest(one)}
        if not connection.execute("SELECT FROM identity.workspace WHERE owner_id = %(owner)s AND id = %(workspace)s",
                                  values).rowcount:
            raise BackupError(f"The workspace of deletion {one['number']} is not in the backup.")
        connection.execute("UPDATE ingest.source SET rights_state = 'deleted' WHERE id = %(target)s "
                           "AND rights_state <> 'deleted'", values)
        # The backup can be older than the request, its number or its end. Each of them is added when it is missing.
        connection.execute("""
            INSERT INTO privacy.request (id, owner_id, workspace_id, actor_id, kind, state, scope_token, confirmed_at)
            VALUES (%(request)s, %(owner)s, %(workspace)s, %(owner)s, 'deletion', 'pending', %(target)s, %(cutoff)s)
            ON CONFLICT (id) DO NOTHING
        """, values)
        connection.execute("""
            INSERT INTO privacy.deletion_record (owner_id, workspace_id, request_id, target_token, cutoff, journal_id,
                journal_seq, prior_digest)
            VALUES (%(owner)s, %(workspace)s, %(request)s, %(target)s, %(cutoff)s, %(journal)s, %(number)s, %(prior)s)
            ON CONFLICT (owner_id, workspace_id, request_id) DO NOTHING
        """, values)
        connection.execute("SELECT privacy.cancel_source(%(request)s)", values)
        connection.execute("UPDATE privacy.deletion_record SET digest = %(digest)s WHERE request_id = %(request)s "
                           "AND digest IS NULL", values)
        connection.execute("SELECT privacy.set_recorded(%(request)s)", values)
        while connection.execute("SELECT privacy.purge_source(%(request)s, 10000)", values).fetchone()[0]:
            pass
        kept = connection.execute("""
            SELECT r.journal_id::text, r.journal_seq, r.target_token::text, r.digest, q.state
            FROM privacy.deletion_record AS r JOIN privacy.request AS q ON q.id = r.request_id
            WHERE q.id = %(request)s AND q.kind = 'deletion' AND q.scope_token = r.target_token
        """, values).fetchone()
        if kept != (one["journal"], one["number"], one["target"], values["digest"], "done"):
            raise BackupError(f"Deletion {one['number']} could not be repeated.")


# Nobody is signed in after a restore, nothing waits to run or to be sent, and no source may be used yet.
END_AUTHORITY = (
    "DELETE FROM identity.transaction_scope", "DELETE FROM identity.challenge", "DELETE FROM identity.session",
    "DELETE FROM identity.setup_approval", "DELETE FROM runtime.mutation_key",
    "DELETE FROM privacy.request WHERE kind = 'export'",
    # A recovery code stays, because it is the way back in. It replaces the authenticator and every code.
    "UPDATE identity.factor SET revoked_at = clock_timestamp() WHERE revoked_at IS NULL AND kind <> 'recovery_code'",
    'UPDATE policy."grant" SET revoked_at = clock_timestamp() WHERE revoked_at IS NULL',
    "UPDATE runtime.attempt SET finished_at = clock_timestamp(), outcome = 'lost' WHERE finished_at IS NULL",
    "UPDATE runtime.job SET state = 'cancelled', lease_expires_at = NULL, lease_proof_hash = NULL "
    "WHERE state IN ('queued', 'retry_wait', 'running')",
    "UPDATE runtime.delivery SET state = 'unknown' WHERE state = 'released'",
    "UPDATE runtime.outbox SET state = CASE state WHEN 'pending' THEN 'suppressed' ELSE 'unknown' END "
    "WHERE state IN ('pending', 'released')",
    "UPDATE ingest.source SET rights_state = 'unconfirmed', rights_revision = rights_revision + 1 "
    "WHERE rights_state = 'confirmed'",
    "UPDATE policy.control SET stopped = true, kill_generation = kill_generation + 1, "
    "privacy_generation = privacy_generation + 1, authority_generation = authority_generation + 1, "
    "personal_generation = authority_generation + 1, revision = revision + 1",
    "INSERT INTO runtime.audit_event (id, owner_id, workspace_id, actor_kind, actor_ref, correlation_id, use_case, "
    "outcome) SELECT gen_random_uuid(), owner_id, workspace_id, 'operator', NULL, gen_random_uuid(), "
    "'privacy.restore', 'allowed' FROM policy.control",
)


def restore(manifest: Path, key_file: Path, folder: Path, port: int, password: str) -> None:
    """Make a closed server in a new folder from a backup. An error names the check that failed.

    The password becomes the one of its administrator. The result stays closed: the operator gives each login a new
    password, and the owner signs in by recovery.
    """
    with restored(manifest, key_file, folder, port, password) as (connection, said):
        # No deletion can join the journal until the restore has kept all of them. The runner tries again later.
        with journal.writing(), connection.transaction():
            _replay(connection, _journal(key_file, said))
            for statement in END_AUTHORITY:
                connection.execute(statement)


def _copied(file: Path, **shapes: str) -> dict:
    """Read one record of the copy. It has these names only, each with a value of this form."""
    try:
        said = json.loads(file.read_bytes())
        if said.keys() == shapes.keys() and all(re.fullmatch(shapes[name], json.dumps(said[name])) for name in said):
            return said
    except FileNotFoundError:
        raise BackupError("The copy does not say where the journal ends.") from None
    except (ValueError, AttributeError):
        pass
    raise BackupError(f"{file.name} is not a record of a copy.")


def trust(folder: Path) -> tuple[int, list[str]]:
    """Take the copy from the other disk on a new laptop, all of it or nothing. It never replaces what is known here.

    Windows knows the files of another laptop by a foreign owner, so nothing here can prove who wrote them. The owner
    has kept the disk and compares the number and the names.
    """
    with journal.writing():
        newest = _copied(folder / journal.COPY, journal=f'"{ID}"', number="0|[1-9][0-9]*", digest=DIGEST)
        known = journal.latest()
        if (newest["number"] == 0) != (newest["digest"] == journal.START) or known and known != newest and (
                newest["number"] <= known["number"] or known["journal"] != newest["journal"]):
            raise BackupError("The copy is older than what is known here, or it belongs to another journal.")
        backups = {}
        for file in folder.glob("*.json"):
            if file.name != journal.COPY:
                one = _copied(file, backup=f'"[0-9]{{8}}T[0-9]{{6}}Z-{ID}"', digest=DIGEST)
                if file.stem != one["backup"]:
                    raise BackupError(f"{file.name} names another backup.")
                backups[one["backup"]] = one["digest"]
        for name, digest in backups.items():
            try:
                if secret_store.load(TRUSTED.format(name)).decode() != digest:
                    raise BackupError(f"The copy contradicts what is known here about {name}.")
            except LookupError:
                continue
        secret_store.save(journal.LATEST, journal.text_of(newest))
        for name, digest in backups.items():
            secret_store.save(TRUSTED.format(name), digest.encode())
    return newest["number"], sorted(backups)


def main(arguments: list[str], ask=getpass, show=print) -> int:
    try:
        match arguments:
            case ["make", folder]:
                show(f"Backup made: {make(Path(folder), os.environ.get('PIP_BACKUP_RECIPIENT', ''))}")
                if not os.environ.get("PIP_CHECKPOINT_FOLDER"):
                    show("No copy of the checkpoint was made. Set PIP_CHECKPOINT_FOLDER to a folder on another disk.")
            case ["restore", manifest, key_file, folder, port]:
                password = ask("New password for the administrator of the restored server: ")
                if len(password) < 15:
                    raise BackupError("Use at least 15 characters.")
                if password != ask("The same password again: "):
                    raise BackupError("The two passwords differ.")
                restore(Path(manifest), Path(key_file), Path(folder), int(port), password)
                show("Restored and checked. The server is stopped and every login of the app is closed.")
            case ["trust", folder]:
                number, names = trust(Path(folder))
                show(f"Deletions in the journal: {number}. Trusted backups: {', '.join(names) or 'none'}")
            case _:
                show("Use: python -B -m app.backup with make FOLDER, restore MANIFEST KEY_FILE NEW_FOLDER PORT, "
                     "or trust FOLDER")
                return 1
    except (BackupError, journal.JournalError) as refusal:
        show(f"Stopped: {refusal}")
        return 1
    except Exception as error:  # The text of an error can hold a private value.
        show(f"Stopped: {trace(error)}.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
