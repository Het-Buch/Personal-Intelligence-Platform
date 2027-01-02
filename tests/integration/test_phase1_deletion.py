"""Delete one made-up source with everything that came from it, whatever stops the program in between."""

from concurrent.futures import ThreadPoolExecutor
import subprocess
from threading import Event
from uuid import uuid4

import pytest
from sqlalchemy.exc import DBAPIError

from app import deletion, journal, local_sink, runner, secret_store
from app.__main__ import app
from app.database import WORKER_ROLE, create_database_engine, pinned
from test_phase1_import import (
    DUE, GUEST, GUEST_SOURCE, HOME, OWNER, SOURCE, UNCONFIRMED, made_up_imports, price_file, record)
from test_phase1_sign_in import serving
from test_phase1_startup import PATCHED_BIN, assert_refused, cluster, uid, wait_for


TABLES = ("ingest.batch", "ingest.preview_row", "ingest.receipt", "evidence.observation", "runtime.job",
          "runtime.attempt", "runtime.outbox", "runtime.delivery", "runtime.mutation_key")


@pytest.fixture
def made(cluster, monkeypatch, tmp_path):
    """Give a test its own notices, journal and key. The jobs of three sources of one owner may run."""
    made = made_up_imports(cluster, monkeypatch, tmp_path)
    monkeypatch.setenv("PIP_PHASE1_WORKER_PASSWORD", made.api_env["PIP_PHASE1_WORKER_PASSWORD"])
    monkeypatch.setattr(local_sink, "FOLDER", tmp_path / "notices")
    monkeypatch.setattr(journal, "FOLDER", tmp_path / "journal")
    monkeypatch.setattr(journal, "LATEST", f"test/{uuid4()}")
    made.start_journal()
    made.sql("UPDATE policy.control SET stopped = false; UPDATE ingest.source SET rights_state = 'confirmed', "
             f"review_due_at = NULL WHERE id IN ({UNCONFIRMED}, {DUE})")
    made.engine, made.key = create_database_engine(WORKER_ROLE), tmp_path / "key.txt"
    keygen = pinned("age", "age/age-keygen.exe")
    subprocess.run([keygen, "-o", made.key], check=True, capture_output=True)
    made.public = subprocess.run([keygen, "-y", made.key], check=True, capture_output=True, text=True).stdout.strip()
    yield made
    secret_store.remove(journal.LATEST)


def ask(browser, source=SOURCE, confirmed=True):
    return browser.send("POST", "/privacy/deletions", {"source": source.strip("'"), "confirmed": confirmed})


def notices():
    return sorted(file.read_text() for file in local_sink.FOLDER.iterdir())


def work(engine):
    while runner.run_next(engine):
        pass


@pytest.mark.parametrize("cluster", [PATCHED_BIN], indirect=True)
def test_a_deleted_source_is_gone_for_good(made, monkeypatch):
    sql, value, visitor, opened, upload, confirm, show, refused, engine, key = (getattr(made, name) for name in (
        "sql", "value", "visitor", "opened", "upload", "confirm", "show", "refused", "engine", "key"))
    monkeypatch.setattr(deletion, "PURGE_ROWS", 2)
    monkeypatch.delenv("PIP_BACKUP_RECIPIENT", raising=False)

    def state(asked):
        return value(f"SELECT state FROM privacy.request WHERE id = '{asked['request_id']}'")

    def amounts():
        return {table: int(value(f"SELECT count(*) FROM {table}")) for table in TABLES}

    with serving():
        owner, guest = visitor(OWNER), visitor(GUEST)
        # What stays: another source of the same owner and a source of someone else, with their notices.
        for browser, source in ((owner, UNCONFIRMED), (guest, GUEST_SOURCE)):
            assert confirm(browser, opened(browser, record(1), record(2), source=source)).status == 201
        work(engine)
        others, kept_notices = amounts(), notices()
        # What goes: three revisions of one record, an open preview, a sent notice and work that still waits.
        first = opened(owner, *(record(number) for number in range(1, 6)))
        assert confirm(owner, first).status == 201
        for revision in ("2", "3"):
            assert confirm(owner, opened(owner, record(1, revision=revision, close="100.5"))).status == 201
        work(engine)
        assert len(notices()) == len(kept_notices) + 3
        waiting = confirm(owner, opened(owner, record(9))).result["receipt"]["job_id"]
        # The cleaner cannot take a row of a source that is not deleted. Only an import that was never confirmed can go.
        full = amounts()
        for table in ("ingest.preview_row", "ingest.batch", "ingest.receipt", "evidence.observation",
                      "runtime.mutation_key", "runtime.delivery", "runtime.outbox"):
            sql(f"SET ROLE pip_record_cleaner; DELETE FROM {table}")
        assert amounts() == full
        preview = opened(owner, record(10))
        export = owner.send("POST", "/privacy/exports", {"source": SOURCE.strip("'")}).result

        # The database keeps these rules by itself, also for a login that skips the checks of the app.
        def tries(statement, *values):
            """Do this directly as the signed-in owner and undo it. Return the code of a refusal."""
            with app.state.database_engine.connect() as connection:
                connection.exec_driver_sql("SELECT identity.bind_session(%s)", (made.tokens[OWNER].encode(),))
                try:
                    connection.exec_driver_sql(statement, values)
                except DBAPIError as error:
                    return error.orig.sqlstate

        request = "INSERT INTO privacy.request (kind, state, scope_token) VALUES (%s, %s, %s)"
        change = "UPDATE ingest.source SET rights_state = %s WHERE id = %s"
        named = SOURCE.strip("'")

        # Nothing is blocked without the public key, a clear yes, or for a source of someone else.
        refused(ask(owner), 503, "not_ready")
        monkeypatch.setenv("PIP_BACKUP_RECIPIENT", made.public)
        refused(ask(owner, confirmed=False), 422, "invalid")
        for source in (GUEST_SOURCE, uid(999)):
            refused(ask(owner, source), 404, "not_available")
        sql("SET session_replication_role = replica; UPDATE identity.session SET "
            f"code_verified_at = created_at - interval '5 minutes' WHERE account_id = {OWNER}")
        refused(ask(owner), 403, "proof_needed")
        assert tries(change, "deleted", named) == "42501"
        sql("SET session_replication_role = replica; UPDATE identity.session SET "
            f"code_verified_at = created_at WHERE account_id = {OWNER}")
        owner = visitor(OWNER)
        assert value(f"SELECT rights_state FROM ingest.source WHERE id = {SOURCE}") == "confirmed"

        assert tries(request, "deletion", "pending", named) == "42501"  # Nothing is blocked yet.
        assert tries(change, "revoked", named) == "42501" and tries(change, "deleted", named) is None

        # The block comes at once. A second request is the first one.
        asked = ask(owner)
        assert (asked.status, asked.result["state"]) == (202, "pending"), asked.text
        assert ask(owner).result == asked.result
        address = f"/privacy/requests/{asked.result['request_id']}"
        assert owner.send("GET", address).result == asked.result
        refused(guest.send("GET", address), 404, "not_available")
        refused(upload(owner, price_file(record(11))), 403, "source_not_allowed")
        for item in (first, preview):
            refused(show(owner, item), 404, "not_available")
            refused(confirm(owner, item), 404, "not_available")
        refused(owner.send("GET", f"/privacy/exports/{export['request_id']}"), 404, "not_available")
        refused(owner.send("POST", "/privacy/exports", {"source": SOURCE.strip("'")}), 404, "not_available")
        # A job that starts before the sweep finds no receipt and makes no notice.
        before = value("SELECT count(*) FROM runtime.outbox")
        work(engine)
        assert value(f"SELECT state FROM runtime.job WHERE id = '{waiting}'") == "failed"
        assert value("SELECT count(*) FROM runtime.outbox") == before

        # Each step can fail. The runner lives, nothing is promised and no row is gone yet.
        full = amounts()

        def fails(*_, **__):
            raise Exception("made up")

        for module, name in ((local_sink, "erase"), (journal, "add"), (journal, "private_folder"),
                             (secret_store, "save")):
            with monkeypatch.context() as patch:
                patch.setattr(module, name, fails)
                runner.sweep(engine)
            assert state(asked.result) == "pending" and amounts() == full
        with monkeypatch.context() as patch:
            patch.delenv("PIP_BACKUP_RECIPIENT")
            runner.sweep(engine)
        assert state(asked.result) == "pending" and amounts() == full
        # The entry has its digest before the file is there. A repeat can never give it another one.
        with pytest.raises(DBAPIError), engine.begin() as connection:
            connection.exec_driver_sql("SELECT privacy.keep_digest(%s, %s)", (asked.result["request_id"], "f" * 64))
        back = f"UPDATE ingest.source SET rights_state = 'confirmed' WHERE id = {SOURCE}"
        assert_refused(made.client, made.admin_env, [(back, "23514")])
        assert tries(request, "export", "open", named) == "42501"

        # Automation may be stopped. The deletion still ends.
        sql("UPDATE policy.control SET stopped = true")
        runner.sweep(engine)
        assert state(asked.result) == "done" and amounts() == others
        assert notices() == sorted(kept_notices + [local_sink.VOID] * 3)
        entry, = journal.read(key, journal.latest())
        assert [entry[name] for name in ("owner", "workspace", "target", "request")] == [
            *(one.strip("'") for one in (OWNER, HOME, SOURCE)), asked.result["request_id"]]
        assert owner.send("GET", address).result["state"] == "done"
        assert ask(owner).result["state"] == "done"
        runner.sweep(engine)
        assert amounts() == others

        # The next deletion follows in the journal, and the other owner never notices.
        assert ask(owner, UNCONFIRMED).status == 202
        runner.sweep(engine)
        assert [one["number"] for one in journal.read(key, journal.latest())] == [1, 2]
        assert confirm(guest, opened(guest, record(3), source=GUEST_SOURCE)).status == 201
        assert value(f"SELECT count(DISTINCT source_id) FROM ingest.batch WHERE owner_id = {GUEST}") == "1"
        assert value("SELECT count(*) FROM ingest.batch WHERE owner_id = " + OWNER) == "0"


@pytest.mark.parametrize("cluster", [PATCHED_BIN], indirect=True)
def test_a_deletion_meets_work_that_is_running(made, monkeypatch):
    value, opened, confirm, engine = made.value, made.opened, made.confirm, made.engine
    monkeypatch.setenv("PIP_BACKUP_RECIPIENT", made.public)
    waits = "wait_event_type = 'Lock' AND usename = 'pip_worker' AND query LIKE '%cancel_source%'"

    def delete():
        deletion.delete_sources(engine, runner.log)

    def nothing_left(asked):
        assert value(f"SELECT state FROM privacy.request WHERE id = '{asked.result['request_id']}'") == "done"
        assert {table: value(f"SELECT count(*) FROM {table}") for table in TABLES} == dict.fromkeys(TABLES, "0")

    with serving(), ThreadPoolExecutor(2) as pool:
        owner = made.visitor(OWNER)

        # A summary has read its receipt before the block. It ends while the deletion waits for it, and leaves a
        # new job behind. That job goes too.
        assert confirm(owner, opened(owner, record(1))).status == 201
        written, go, publish = Event(), Event(), runner.publish

        def slow(connection, job):
            publish(connection, job)
            written.set()
            assert go.wait(20)

        with monkeypatch.context() as patch:
            patch.setattr(runner, "publish", slow)
            summary = pool.submit(runner.run_next, engine)
            try:
                assert written.wait(20)
                asked = ask(owner)
                assert asked.status == 202, asked.text
                deleting = pool.submit(delete)
                wait_for(made.sql, waits)
            finally:
                go.set()
            assert summary.result(20)
            deleting.result(20)
        nothing_left(asked)
        assert not runner.run_next(engine) and not local_sink.FOLDER.exists()

        # The sign-in of the owner has changed, so a waiting job gets a replacement at the same moment.
        assert confirm(owner, opened(owner, record(2), source=DUE)).status == 201
        made.sql(f"SET session_replication_role = replica; UPDATE policy.control SET "
                 f"authority_generation = authority_generation + 1 WHERE owner_id = {OWNER}")
        asked = ask(owner, DUE)
        assert asked.status == 202, asked.text
        with engine.begin() as connection:
            assert connection.exec_driver_sql("SELECT runtime.refresh_job()").scalar_one() is True
            deleting = pool.submit(delete)
            wait_for(made.sql, waits)
        deleting.result(20)
        nothing_left(asked)

        # A notice is on its way. The deletion comes first, so the worker finds the name taken and its job gone.
        assert confirm(owner, opened(owner, record(3), source=UNCONFIRMED)).status == 201
        assert runner.run_next(engine)
        send, answers = local_sink.send, []

        def late(key, text):
            answers.append(ask(owner, UNCONFIRMED))
            delete()
            answers.append(send(key, text))
            return answers[-1]

        with monkeypatch.context() as patch:
            patch.setattr(local_sink, "send", late)
            assert runner.run_next(engine)
        assert answers[0].status == 202 and answers[1:] == [False]
        nothing_left(answers[0])
        assert notices() == [local_sink.VOID] and not runner.run_next(engine)

        # Two deletions that each need several sweeps do not hold each other up.
        made.sql("INSERT INTO ingest.source (id, owner_id, workspace_id, provider, purpose, rights_state) SELECT "
                 f"('00000000-0000-4000-8000-00000000090' || n)::uuid, {OWNER}, {HOME}, 'more_' || n, 'daily_prices', "
                 "'confirmed' FROM generate_series(1, 2) AS n")
        more = [uid(901), uid(902)]
        for source in more:
            assert confirm(owner, opened(owner, record(4), source=source)).status == 201
        monkeypatch.setattr(deletion, "PURGE_SECONDS", 0)
        both = [ask(owner, source) for source in more]
        delete()
        states = "SELECT string_agg(DISTINCT state, ' ') FROM privacy.request"
        assert value(states) == "done recorded"
        for _ in range(5):
            delete()
        for asked in both:
            nothing_left(asked)
        assert [one["number"] for one in journal.read(made.key, journal.latest())] == [1, 2, 3, 4, 5]
