"""The five checks that the owner runs at the end of Phase 1. Everything in them is made up.

Each one starts its own database and the real app, prints what it saw, and removes everything at the end.
"""

from pathlib import Path
import secrets
import subprocess
import sys
import time
from types import SimpleNamespace
from uuid import uuid4

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "integration"))

from app import backup, credentials, deletion, journal, local_sink, runner, secret_store, setup  # noqa: E402
from app.__main__ import app  # noqa: E402
from app.database import SETUP_ROLE, SYNTHETIC_DATABASE, WORKER_ROLE, create_database_engine, pinned  # noqa: E402
from test_phase1_import import GUEST, GUEST_SOURCE, OWNER, SOURCE, UNCONFIRMED, made_up_imports, price_file, record  # noqa: E402
from test_phase1_sign_in import SESSION, Browser, serving  # noqa: E402
from test_phase1_startup import PATCHED_BIN, ROOT, cluster, held, wait_for  # noqa: E402


RESTORE_PORT, RESTORE_LIMIT = 5000, 4 * 60 * 60
ROWS = 50_000
pytestmark = pytest.mark.parametrize("cluster", [PATCHED_BIN], indirect=True)


def say(text):
    print(f"\n  {text}", flush=True)


@pytest.fixture
def made(cluster, monkeypatch, tmp_path):
    """Two people who can really sign in, each with a source of prices. No session is open yet."""
    made = made_up_imports(cluster, monkeypatch, tmp_path)
    monkeypatch.setenv("PIP_PHASE1_WORKER_PASSWORD", made.api_env["PIP_PHASE1_WORKER_PASSWORD"])
    monkeypatch.setattr(secret_store, "PREFIX", f"PIP test {secrets.token_hex(4)}")
    monkeypatch.setattr(local_sink, "FOLDER", tmp_path / "notices")
    monkeypatch.setattr(journal, "FOLDER", tmp_path / "journal")
    saved, save = set(), secret_store.save
    monkeypatch.setattr(secret_store, "save", lambda name, secret: (saved.add(name), save(name, secret)))
    made.start_journal()
    people = []
    for number, account in enumerate((OWNER, GUEST), 1):
        person = SimpleNamespace(login=f"madeup{number}@gmail.com", password=f"a made-up phrase number {number}",
                                 secret=secrets.token_bytes(20), codes=credentials.new_recovery_codes())
        reference = uuid4()
        secret_store.save(f"authenticator/{reference}", person.secret)
        rows = [f"(gen_random_uuid(), {account}, 'totp', '{reference}', NULL, 0)"] + [
            f"(gen_random_uuid(), {account}, 'recovery_code', NULL, "
            f"'{credentials.hash_password(credentials.plain_recovery_code(code))}', NULL)" for code in person.codes[:2]]
        made.sql(f"SET session_replication_role = replica; DELETE FROM identity.session WHERE account_id = {account}; "
                 f"UPDATE identity.account SET login = '{person.login}', "
                 f"password_hash = '{credentials.hash_password(person.password)}' "
                 f"WHERE id = {account}; INSERT INTO identity.factor (id, account_id, kind, secret_ref, recovery_hash, "
                 f"last_step) VALUES {', '.join(rows)}")
        people.append(person)
    made.sql("UPDATE policy.control SET stopped = false")
    made.owner, made.guest = people
    yield made
    for name in saved:
        secret_store.remove(name)


USED = {}


def code(secret):
    """Give a code with some time left, and never the same one twice, because the app takes each code once."""
    if time.time() % 30 > 22 or USED.get(secret) == int(time.time()) // 30:
        time.sleep(30.2 - time.time() % 30)
    USED[secret] = int(time.time()) // 30
    return credentials._authenticator_code(secret, USED[secret])


def sign_in(person):
    """Sign in as a person does: the page, the password, then the code of the authenticator."""
    browser = Browser()
    assert browser.send("GET", "/session").status == 401
    answer = browser.send("POST", "/auth/login", {"email": person.login, "password": person.password})
    assert answer.status == 200, answer.text
    answer = browser.send("POST", "/auth/verify", {"challenge": answer.result["challenge"], "code": code(person.secret)})
    assert answer.status == 200 and browser.cookies[SESSION], answer.text
    return browser


def test_own_record(made):
    with serving():
        owner = sign_in(made.owner)
        say("Owner A signed in with the password and a code of the authenticator.")
        item = made.opened(owner, record(1, close="100.25"))
        assert made.confirm(owner, item).status == 201 and made.kept() == 1
        answer = made.show(owner, item)
        assert answer.status == 200 and answer.result["rows"][0]["values"]["close"] == "100.25", answer.text
        say(f"Owner A opened their own record: {answer.result['rows'][0]['values']['listing_id']}, close 100.25.")


def test_other_owner_record(made):
    with serving():
        owner, guest = sign_in(made.owner), sign_in(made.guest)
        item = made.opened(guest, record(7, open="777.5", high="777.5", low="777.5", close="777.5"), source=GUEST_SOURCE)
        assert made.confirm(guest, item).status == 201
        assert made.show(guest, item).status == 200
        answer = made.show(owner, item)
        assert answer.status == 404 and "777.5" not in answer.text and "TEST-7" not in answer.text
        say("Owner A asked for the address of a record of owner B. The app answered: not available. No data came back.")
        found = []
        for person in (owner, guest):
            with app.state.database_engine.connect() as connection:
                connection.exec_driver_sql("SELECT identity.bind_session(%s)", (person.cookies[SESSION].encode(),))
                found.append(connection.exec_driver_sql("SELECT count(*) FROM evidence.observation").scalar_one())
        assert found == [0, 1] and made.kept() == 1
        say("The database itself was asked for the one kept record. With A's rights it shows 0, with B's rights 1.")


def test_import_replay(made):
    engine = create_database_engine(WORKER_ROLE)
    with serving():
        owner = sign_in(made.owner)
        for turn in ("first", "second"):
            assert made.confirm(owner, made.opened(owner, record(1))).status == 201
            while runner.run_next(engine):
                pass
            notices = made.value("SELECT count(*) FROM runtime.outbox")
            say(f"After the {turn} import of the same file: {made.kept()} kept record, {notices} notice.")
            assert (made.kept(), notices) == (1, "1")
        repeated = made.opened(owner, record(2))
        answers = [made.confirm(owner, repeated) for _ in range(2)]
        assert answers[0].result["receipt"] == answers[1].result["receipt"] and made.kept() == 2
        jobs = made.value("SELECT count(*) FROM runtime.job WHERE kind = 'import_summary' AND input ->> 'receipt_id' = "
                          f"'{answers[0].result['receipt']['id']}'")
        assert jobs == "1"
        say("The same confirmation was sent twice. It kept one record and made one job.")


def test_job_recovery(made):
    def start():
        return subprocess.Popen([sys.executable, "-B", "-m", "app.runner"], cwd=ROOT, env=made.api_env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def job():
        return made.value("SELECT state, attempts FROM runtime.job WHERE kind = 'import_summary'")

    with serving():
        owner = sign_in(made.owner)
        assert made.confirm(owner, made.opened(owner, record(1))).status == 201
    with held(made.client, made.admin_env, made.sql, "LOCK TABLE ingest.receipt IN ACCESS EXCLUSIVE MODE"):
        program = start()
        try:
            wait_for(made.sql, "wait_event_type = 'Lock' AND usename = 'pip_worker' "
                               "AND query LIKE '%committed_count%'", 60)
        finally:
            program.kill()
            program.wait()
    assert job() == "running|1"
    say("The program was killed in the middle of a job. The test now ends its two-minute wait at once.")
    made.sql("SET session_replication_role = replica; UPDATE runtime.job SET lease_expires_at = now() "
             "WHERE state = 'running'")
    program = start()
    try:
        until = time.monotonic() + 60
        while job() != "done|2":
            assert time.monotonic() < until, job()
            time.sleep(0.5)
    finally:
        program.kill()
        program.wait()
    done = made.value("SELECT count(*) FROM runtime.attempt WHERE outcome = 'done' AND job_id = "
                      "(SELECT id FROM runtime.job WHERE kind = 'import_summary')")
    notices = made.value("SELECT count(*) FROM runtime.outbox")
    assert (done, notices) == ("1", "1")
    say("The program was started again. The job finished once and made one notice.")


def test_backup_restore(made, monkeypatch, tmp_path):
    key, password = tmp_path / "key.txt", secrets.token_hex(16)
    keygen = pinned("age", "age/age-keygen.exe")
    subprocess.run([keygen, "-o", key], check=True, capture_output=True)
    public = subprocess.run([keygen, "-y", key], check=True, capture_output=True, text=True).stdout.strip()
    planted = f"planted-{secrets.token_hex(8)}"
    made.sql(f"ALTER ROLE pip_backup LOGIN PASSWORD '{password}'; UPDATE ingest.source SET rights_state = 'confirmed' "
             f"WHERE id = {UNCONFIRMED}")
    monkeypatch.setenv("PIP_PHASE1_BACKUP_PASSWORD", password)
    monkeypatch.setenv("PIP_BACKUP_RECIPIENT", public)
    monkeypatch.setenv("PIP_CHECKPOINT_FOLDER", str(tmp_path / "copy"))

    with serving():
        owner, guest = sign_in(made.owner), sign_in(made.guest)
        full = made.upload(owner, price_file(*(record(number) for number in range(100_000, 100_000 + ROWS))))
        assert full.status == 201 and made.confirm(owner, full.result).status == 201
        gone = made.opened(owner, record(1, source_record_id=planted), source=UNCONFIRMED)
        assert made.confirm(owner, gone).status == 201
        theirs = made.opened(guest, record(7), source=GUEST_SOURCE)
        assert made.confirm(guest, theirs).status == 201
        begun = time.monotonic()
        said = []
        assert backup.main(["make", str(tmp_path / "backups")], show=said.append) == 0, said
        say(f"Backup of {made.kept()} records made in {time.monotonic() - begun:.0f} seconds.")
        answer = owner.send("POST", "/privacy/deletions", {"source": UNCONFIRMED.strip("'"), "confirmed": True})
        assert answer.status == 202, answer.text
        deletion.delete_sources(create_database_engine(WORKER_ROLE), runner.log)
        assert owner.send("GET", f"/privacy/requests/{answer.result['request_id']}").result["state"] == "done"
        say("After the backup, owner A deleted one source.")

    def search():
        """Look for the planted record in every file of this test, except inside a database folder."""
        for file in tmp_path.rglob("*"):
            if file.is_file() and "data" not in file.relative_to(tmp_path).parts:
                assert planted.encode() not in file.read_bytes(), file
        # A dump is compressed, so a search in it proves little. Each file of the backup has to be sealed.
        sealed = list((tmp_path / "backups").iterdir())
        assert len(sealed) == 2 and all(file.read_bytes().startswith(b"age-encryption.org/v1") for file in sealed)

    search()
    say("Both files of the backup are sealed.")

    manifest, = (tmp_path / "backups").glob("*.manifest.age")
    begun = time.monotonic()
    words = ["restore", str(manifest), str(key), str(tmp_path / "restored"), str(RESTORE_PORT)]
    assert backup.main(words, ask=lambda _: password, show=said.append) == 0, said
    with backup.server(tmp_path / "restored", RESTORE_PORT):
        with backup.connect(RESTORE_PORT, SYNTHETIC_DATABASE, backup.OPERATOR, password) as operator:
            counts = operator.execute("SELECT count(*), count(DISTINCT owner_id) FROM evidence.observation").fetchone()
            assert counts == (ROWS + 1, 2)
            say(f"Restored: {counts[0]} records of 2 owners. The deleted source did not come back.")
            # The operator opens the logins. The passwords of the programs stay the same here.
            for role, name in (("pip_api", "PIP_PHASE1_DB_PASSWORD"), ("pip_sign_in", "PIP_PHASE1_SIGN_IN_PASSWORD")):
                operator.execute(f"ALTER ROLE {role} LOGIN PASSWORD '{made.api_env[name]}'")
            operator.execute(f"ALTER ROLE pip_setup LOGIN PASSWORD '{password}'")
        monkeypatch.setenv("PIP_PHASE1_DB_PORT", str(RESTORE_PORT))
        monkeypatch.setenv("PIP_PHASE1_SETUP_PASSWORD", password)
        with serving():
            assert owner.send("GET", "/session").status == 401
            old = Browser()
            old.send("GET", "/session")
            answer = old.send("POST", "/auth/login", {"email": made.owner.login, "password": made.owner.password})
            answer = old.send("POST", "/auth/verify", {"challenge": answer.result["challenge"],
                                                       "code": code(made.owner.secret)})
            assert answer.status == 401, answer.text
            say("The old session and the old authenticator are refused.")

            shown, address = [], credentials.authenticator_address
            monkeypatch.setattr(credentials, "authenticator_address",
                                lambda login, secret: (shown.append(secret), address(login, secret))[1])
            hidden = iter((made.owner.password, made.owner.codes[0]))

            def ask(question):
                return made.owner.login if "address" in question else code(shown[-1]) if "6-digit" in question else ""

            setup.recover(create_database_engine(SETUP_ROLE), ask, lambda _: next(hidden), lambda _: None)
            made.owner.secret = shown[-1]
            owner = sign_in(made.owner)
            assert made.show(owner, full.result).status == 200 and made.show(owner, theirs).status == 404
            assert made.show(owner, gone).status == 404
            say("Recovery gave a new authenticator. Owner A reads their own records, and not those of owner B.")
    took = time.monotonic() - begun
    search()
    say("After the restore too, no file of this test outside the database folders shows a planted record.")
    assert took < RESTORE_LIMIT
    say(f"From the start of the restore to signing in again: {took / 60:.1f} minutes. The limit is 4 hours.")
