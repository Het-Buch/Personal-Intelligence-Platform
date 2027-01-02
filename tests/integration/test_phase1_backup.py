"""Make a sealed backup of made-up records and open it in a closed new server."""

from concurrent.futures import ThreadPoolExecutor
import json
import secrets
import subprocess
from uuid import uuid4

import pytest

from app import backup, deletion, journal, local_sink, runner, secret_store
from app.database import LOGIN_ROLES, SYNTHETIC_DATABASE, WORKER_ROLE, create_database_engine, pinned
from test_phase1_import import GUEST, GUEST_SOURCE, HOME, OWNER, SOURCE, made_up_imports, record
from test_phase1_sign_in import serving
from test_phase1_startup import ADMIN, DB_PORT, PATCHED_BIN, assert_port_closed, cluster, uid


PORT = 5000


@pytest.fixture
def made(cluster, monkeypatch, tmp_path):
    """Give a test two owners with imports, a login for backups, and its own keys, journal and notices."""
    made = made_up_imports(cluster, monkeypatch, tmp_path)
    program, pairs = pinned("age", "age/age-keygen.exe"), []
    for name in ("owner.txt", "other.txt"):
        subprocess.run([program, "-o", tmp_path / name], check=True, capture_output=True)
        pairs += [tmp_path / name, subprocess.run([program, "-y", tmp_path / name], check=True, capture_output=True,
                                                  text=True).stdout.strip()]
    made.key, made.public, made.other, _ = pairs
    made.password = secrets.token_hex(32)
    made.sql(f"ALTER ROLE pip_backup LOGIN PASSWORD '{made.password}'; UPDATE policy.control SET stopped = false")
    monkeypatch.setenv("PIP_PHASE1_BACKUP_PASSWORD", made.password)
    monkeypatch.setenv("PIP_BACKUP_RECIPIENT", made.public)
    monkeypatch.setenv("PIP_PHASE1_WORKER_PASSWORD", made.api_env["PIP_PHASE1_WORKER_PASSWORD"])
    monkeypatch.setattr(local_sink, "FOLDER", tmp_path / "notices")
    monkeypatch.setattr(journal, "FOLDER", tmp_path / "journal")
    made.folder, made.copy, made.tries, made.laptops = tmp_path / "backups", tmp_path / "copy", 0, []
    monkeypatch.setenv("PIP_CHECKPOINT_FOLDER", str(made.copy))

    def new_laptop():
        """Forget what Windows keeps, as on another laptop."""
        made.laptops.append(f"test/{uuid4()}")
        monkeypatch.setattr(journal, "LATEST", f"{made.laptops[-1]}/latest")
        monkeypatch.setattr(backup, "TRUSTED", f"{made.laptops[-1]}/{{}}")
        monkeypatch.setattr(backup, "NEWEST_BACKUP", f"{made.laptops[-1]}/newest")

    made.new_laptop = new_laptop
    new_laptop()
    made.start_journal()

    def refused(words, manifest, key_file=made.key):
        made.tries += 1
        with pytest.raises(backup.BackupError, match=words):
            backup.restore(manifest, key_file, tmp_path / f"refused-{made.tries}", PORT, made.password)
        assert_port_closed(PORT)
        assert not [file for file in (tmp_path / f"refused-{made.tries}").glob("*")]  # No row of it stays readable.

    made.not_restored = refused
    yield made
    made_files = made.folder.glob("*.manifest.age")
    names = ["latest", "newest", *(file.name.removesuffix(".manifest.age") for file in made_files)]
    for laptop in made.laptops:
        for name in names:
            secret_store.remove(f"{laptop}/{name}")


@pytest.mark.parametrize("cluster", [PATCHED_BIN], indirect=True)
def test_the_rules_tell_a_changed_trigger(made):
    """Brackets that change the meaning of a trigger count. Brackets without a meaning do not."""
    with backup.connect(DB_PORT, SYNTHETIC_DATABASE, ADMIN, made.admin_env["PGPASSWORD"]) as connection:
        def rules(condition):
            with connection.transaction(force_rollback=True):
                connection.execute("CREATE TRIGGER made_up BEFORE UPDATE ON identity.account FOR EACH ROW WHEN "
                                   f"({condition}) EXECUTE FUNCTION identity.reject_change()")
                return connection.execute(backup.RULES).fetchone()[0]

        one, two, three = (f"OLD.state = '{state}'" for state in ("active", "disabled", "other"))
        assert rules(f"{one} OR ({two} AND {three})") == rules(f"{one} OR {two} AND {three}")
        assert rules(f"({one} OR {two}) OR {three}") == rules(f"{one} OR {two} OR {three}")
        assert rules(f"{one} OR ({two} AND {three})") != rules(f"({one} OR {two}) AND {three}")


@pytest.mark.parametrize("cluster", [PATCHED_BIN], indirect=True)
def test_a_backup_opens_in_a_closed_server(made, monkeypatch, tmp_path):
    with serving():
        for person, source in ((OWNER, SOURCE), (GUEST, GUEST_SOURCE)):
            browser = made.visitor(person)
            lines = [record(number) for number in range(1, 6)]
            assert made.confirm(browser, made.opened(browser, *lines, source=source)).status == 201

    said = []
    assert backup.main(["make", str(made.folder)], show=said.append) == 0 and len(said) == 1, said
    with pytest.raises(Exception, match="permission denied for database"):
        backup.connect(DB_PORT, "postgres", "pip_backup", made.password)
    manifest, = made.folder.glob("*.manifest.age")
    name = manifest.name.removesuffix(".manifest.age")
    # Nothing readable is left, and only the two sealed files are there.
    files = sorted(made.folder.iterdir())
    assert [file.name for file in files] == [f"{name}.dump.age", f"{name}.manifest.age"]
    for file in files:
        content = file.read_bytes()
        assert content.startswith(b"age-encryption.org/v1") and b"record-" not in content and b"PGDMP" not in content

    with backup.restored(manifest, made.key, tmp_path / "restored", PORT, made.password) as (connection, _):
        assert connection.execute("SELECT count(*), count(DISTINCT owner_id) FROM evidence.observation"
                                  ).fetchone() == (10, 2)
        # The server is closed for every login of the app, and the original goes on beside it.
        assert connection.execute("SELECT count(*) FROM pg_roles WHERE rolname = ANY (%s) AND NOT rolcanlogin",
                                  (LOGIN_ROLES,)).fetchone() == (len(LOGIN_ROLES),)
        assert made.kept() == 10
        # A second restore into the same folder is refused, and the first one goes on.
        with pytest.raises(backup.BackupError, match="does not exist yet"):
            backup.restore(manifest, made.key, tmp_path / "restored", PORT, made.password)
        assert connection.execute("SELECT count(*) FROM evidence.observation").fetchone() == (10,)
        assert (tmp_path / "restored" / "data" / "PG_VERSION").exists()
    assert_port_closed(PORT)

    # A folder belongs to the restore that made it. Another one is refused and leaves what is in it, also when empty.
    taken = tmp_path / "taken"
    for content in (None, "records of another restore"):
        if content:
            (taken / "data").mkdir()
            (taken / "data" / "theirs").write_text(content)
        else:
            taken.mkdir()
        with pytest.raises(backup.BackupError, match="does not exist yet"):
            backup.restore(manifest, made.key, taken, PORT, made.password)
    assert (taken / "data" / "theirs").read_text() == content

    made.not_restored("This key does not open", manifest, made.other)
    for file, words in ((files[0], "does not belong"), (manifest, "not the one that was made")):
        content = file.read_bytes()
        file.write_bytes(content[:-1] + bytes([content[-1] ^ 1]))
        made.not_restored(words, manifest)
        file.write_bytes(content)
    copy = manifest.with_name("unknown.manifest.age")
    copy.write_bytes(manifest.read_bytes())
    made.not_restored("No trusted digest", copy)
    copy.unlink()

    # A lost checkpoint is not the same as no deletion, and nothing makes it again.
    mark = journal.latest()
    secret_store.remove(journal.LATEST)
    made.not_restored("no checkpoint", manifest)
    assert backup.main(["make", str(made.folder)], show=said.append) == 1 and "is missing" in said[-1]
    with pytest.raises(journal.JournalError, match="not on this laptop"):
        journal.start(lambda _: mark["journal"])
    secret_store.save(journal.LATEST, journal.text_of(journal.zero(uuid4())))
    made.not_restored("another journal", manifest)
    secret_store.save(journal.LATEST, journal.text_of(mark))

    # What was checked is loaded, also when the original changes after that.
    load, content = backup._load, files[0].read_bytes()

    def change_then_load(*arguments):
        files[0].write_bytes(b"something else")
        load(*arguments)

    with monkeypatch.context() as patch:
        patch.setattr(backup, "_load", change_then_load)
        with backup.restored(manifest, made.key, tmp_path / "checked", PORT, made.password):
            assert [file.name for file in (tmp_path / "checked").glob("*.age")] == []
    files[0].write_bytes(content)

    # A new laptop trusts nothing until it has the copy from the other disk.
    made.new_laptop()
    made.not_restored("No trusted digest", manifest)
    assert backup.main(["trust", str(made.copy)], show=said.append) == 0 and said[-1] == (
        f"Deletions in the journal: 0. Trusted backups: {name}")
    words = ["restore", str(manifest), str(made.key), str(tmp_path / "again"), str(PORT)]
    assert backup.main(words, ask=lambda _: "too short", show=said.append) == 1 and "15 characters" in said[-1]
    typed = iter((made.password, made.password[:-1]))
    assert backup.main(words, ask=lambda _: next(typed), show=said.append) == 1 and "passwords differ" in said[-1]
    assert backup.main(words, ask=lambda _: made.password, show=said.append) == 0, said
    assert backup.main(words, ask=lambda _: made.password, show=said.append) == 1 and "does not exist yet" in said[-1]
    assert backup.main([], show=said.append) == 1
    (made.copy / journal.COPY).unlink()
    assert backup.main(["trust", str(made.copy)], show=said.append) == 1 and "where the journal ends" in said[-1]


@pytest.mark.parametrize("cluster", [PATCHED_BIN], indirect=True)
def test_a_restore_repeats_deletions_and_ends_authority(made, monkeypatch, tmp_path):
    engine, value = create_database_engine(WORKER_ROLE), made.value
    *early, late, newer = sources = [uid(number) for number in range(901, 907)]

    def add(*new):
        for source in new:
            made.sql(f"INSERT INTO ingest.source (id, owner_id, workspace_id, provider, purpose, rights_state) VALUES "
                     f"({source}, {OWNER}, {HOME}, 'made_' || right({source}, 3), 'daily_prices', 'confirmed')")
            assert made.confirm(owner, made.opened(owner, record(1), record(2), source=source)).status == 201

    def ask(source):
        answer = owner.send("POST", "/privacy/deletions", {"source": source.strip("'"), "confirmed": True})
        assert answer.status == 202, answer.text

    def delete():
        deletion.delete_sources(engine, runner.log)

    def states():
        return value("SELECT string_agg(state, ' ' ORDER BY confirmed_at) FROM privacy.request")

    with serving():
        owner, guest = made.visitor(OWNER), made.visitor(GUEST)
        add(*early, late)
        # At the backup one deletion is done, one still has its rows, one has only its number and one not even that.
        ask(early[0])
        delete()
        monkeypatch.setattr(deletion, "PURGE_SECONDS", 0)
        ask(early[1])
        delete()
        with monkeypatch.context() as patch:
            patch.setattr(journal, "add", lambda *_: 1 / 0)
            ask(early[2])
            ask(early[3])
            delete()
        assert states() == "done recorded pending pending"
        assert value("SELECT count(*), count(digest) FROM privacy.deletion_record") == "3|3"
        assert made.confirm(guest, made.opened(guest, record(1), source=GUEST_SOURCE)).status == 201
        made.sql("INSERT INTO identity.factor (id, account_id, kind, secret_ref, last_step) VALUES "
                 f"(gen_random_uuid(), {OWNER}, 'totp', gen_random_uuid(), 1); INSERT INTO identity.factor (id, "
                 f"account_id, kind, recovery_hash) VALUES (gen_random_uuid(), {OWNER}, 'recovery_code', "
                 f"'{made.encoded}')")
        describe = backup.describe

        def meanwhile(connection):
            """One more source goes while the backup is being made. So its rows are in it, and its deletion is not."""
            said = describe(connection)
            ask(late)
            delete()
            return said

        with monkeypatch.context() as patch:
            patch.setattr(backup, "describe", meanwhile)
            manifest = backup.make(made.folder, made.public)

        # After the backup all of them end. The newest source is not in the backup at all.
        add(newer)
        ask(newer)
        monkeypatch.setattr(deletion, "PURGE_SECONDS", 10)
        for _ in range(3):
            delete()
        assert states() == " ".join(["done"] * 6)
        want = value("SELECT string_agg(concat_ws(' ', journal_id, journal_seq, target_token, digest), ',' "
                     "ORDER BY journal_seq) FROM privacy.deletion_record")

    # A journal that was lost, cut, or is older than its checkpoint keeps the restore closed.
    files = sorted(journal.FOLDER.glob("*.age"))
    content = files[-1].read_bytes()
    files[-1].unlink()
    made.not_restored("does not end at its checkpoint", manifest)

    # A backup that a restore would refuse is not made, and the newest good one stays the newest.
    def not_made(words):
        before, said = (sorted(made.folder.iterdir()), secret_store.load(backup.NEWEST_BACKUP)), []
        assert backup.main(["make", str(made.folder)], show=said.append) == 1 and words in said[0], said
        assert (sorted(made.folder.iterdir()), secret_store.load(backup.NEWEST_BACKUP)) == before

    not_made("has not every entry")
    files[-1].write_bytes(content)
    with monkeypatch.context() as patch:  # The checkpoint is behind the database, or it says something else.
        patch.setenv("PIP_CHECKPOINT_FOLDER", str(tmp_path / "other copy"))
        newest = journal.latest()
        for change in ({"number": newest["number"] - 1}, {"digest": "1" * 64}):
            secret_store.save(journal.LATEST, json.dumps({**newest, **change}).encode())
            (tmp_path / "other copy" / journal.COPY).unlink(missing_ok=True)
            not_made("not in the journal")
        secret_store.save(journal.LATEST, journal.text_of(newest))
    with monkeypatch.context() as patch:
        patch.setattr(journal, "FOLDER", tmp_path / "lost")
        made.not_restored("does not end at its checkpoint", manifest)
        patch.setattr(journal, "LATEST", f"test/{uuid4()}")
        made.not_restored("no checkpoint", manifest)

    # On a new laptop the copy names the newest deletion, although it is newer than the backup.
    newest = journal.latest()
    made.new_laptop()
    assert backup.trust(made.copy) == (6, [manifest.name.removesuffix(".manifest.age")])
    assert journal.latest() == newest
    ended, held = backup.END_AUTHORITY, []

    def last_steps():
        """The journal is still held at the last statement before the restore is kept."""
        yield from ended
        with ThreadPoolExecutor(1) as another, pytest.raises(TimeoutError):
            another.submit(take).result()
        held.append(True)

    def take():
        with secret_store.alone(journal.LATEST, 0.2):
            pass

    with monkeypatch.context() as patch:
        patch.setattr(backup, "END_AUTHORITY", last_steps())
        backup.restore(manifest, made.key, tmp_path / "restored", PORT, made.password)
    assert held == [True]
    assert_port_closed(PORT)
    with backup.server(tmp_path / "restored", PORT), backup.connect(
            PORT, SYNTHETIC_DATABASE, backup.OPERATOR, made.password) as connection:
        def one(query):
            return connection.execute(query).fetchone()[0]

        assert one("SELECT string_agg(concat_ws(' ', journal_id, journal_seq, target_token, digest), ',' "
                   "ORDER BY journal_seq) FROM privacy.deletion_record") == want
        assert one("SELECT string_agg(DISTINCT state, ' ') FROM privacy.request") == "done"
        for table in ("ingest.batch", "ingest.receipt", "evidence.observation"):
            assert connection.execute(f"SELECT count(*), count(*) FILTER (WHERE owner_id = {OWNER}) FROM {table}"
                                      ).fetchone() == (1, 0), table
        assert one(f"SELECT string_agg(DISTINCT rights_state, ' ') FROM ingest.source WHERE id::text IN "
                   f"({', '.join(sources)})") == "deleted"
        assert one("SELECT count(*) FROM ingest.source WHERE rights_state = 'confirmed'") == 0
        # Nobody is signed in, nothing waits, and everything stays stopped.
        assert one("SELECT (SELECT count(*) FROM identity.session) + (SELECT count(*) FROM runtime.mutation_key)") == 0
        assert one("SELECT count(*) FROM runtime.job WHERE state IN ('queued', 'retry_wait', 'running')") == 0
        assert one("SELECT bool_and(stopped AND authority_generation > 1 AND privacy_generation > 1) "
                   "FROM policy.control")
        # The old authenticator is gone. The way back in is the password with a recovery code.
        assert one("SELECT string_agg(kind, ' ') FROM identity.factor WHERE revoked_at IS NULL") == "recovery_code"
        assert one("SELECT count(*) FROM identity.recovery_account('made.up1@gmail.com') WHERE secret_ref IS NULL") == 1
        # The next deletion goes on where the journal ends.
        asked = uuid4()
        connection.execute(f"UPDATE ingest.source SET rights_state = 'deleted' WHERE id = {SOURCE}")
        connection.execute("INSERT INTO privacy.request (id, owner_id, workspace_id, actor_id, kind, state, "
                           f"scope_token) VALUES (%s, {OWNER}, {HOME}, {OWNER}, 'deletion', 'pending', {SOURCE})", (asked,))
        assert connection.execute("SELECT number, prior, journal::text FROM privacy.number_entry(%s)", (asked,)
                                  ).fetchone() == (7, newest["digest"], newest["journal"])
        connection.execute(f"ALTER ROLE pip_api PASSWORD '{made.password}'")
        connection.commit()
        # The login of the app is closed until the operator opens it. An old session stays useless after that.
        with pytest.raises(Exception, match="not permitted to log in"):
            backup.connect(PORT, SYNTHETIC_DATABASE, "pip_api", made.password)
        connection.execute(f"ALTER ROLE pip_api LOGIN PASSWORD '{made.password}'")
        connection.commit()
        with backup.connect(PORT, SYNTHETIC_DATABASE, "pip_api", made.password) as app, pytest.raises(
                Exception, match="scope was refused"):
            app.execute("SELECT identity.bind_session(%s)", (made.tokens[OWNER].encode(),))
