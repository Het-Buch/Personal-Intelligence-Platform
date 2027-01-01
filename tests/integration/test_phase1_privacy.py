"""Export made-up prices to their owner only, and remove old records without touching evidence."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy.exc import DBAPIError

from app import privacy, runner
from app.__main__ import app
from app.database import WORKER_ROLE, create_database_engine
from test_phase1_import import GUEST, GUEST_SOURCE, OWNER, SOURCE, UNCONFIRMED, made_up_imports, record
from test_phase1_sign_in import Browser, serving
from test_phase1_startup import PATCHED_BIN, assert_refused, cluster, held, insert, uid, wait_for


@pytest.mark.parametrize("cluster", [PATCHED_BIN], indirect=True)
def test_export_and_old_records(cluster, monkeypatch, tmp_path):
    made = made_up_imports(cluster, monkeypatch, tmp_path)
    sql, value, visitor, opened, correct, confirm, show, kept, refused = (getattr(made, name) for name in (
        "sql", "value", "visitor", "opened", "correct", "confirm", "show", "kept", "refused"))
    monkeypatch.setenv("PIP_PHASE1_WORKER_PASSWORD", made.api_env["PIP_PHASE1_WORKER_PASSWORD"])
    monkeypatch.setattr(privacy, "PART_ROWS", 3)

    def force(statement):
        """Change what no login may change, such as the age of a record."""
        sql(f"SET session_replication_role = replica; {statement}")

    def ask(browser, source=SOURCE):
        return browser.send("POST", "/privacy/exports", {"source": source.strip("'")})

    def parts(browser, export):
        """Load every part and return the source, the imports and all prices."""
        prices, after = [], ""
        while True:
            answer = browser.send("GET", f"/privacy/exports/{export['request_id']}{after}")
            assert answer.status == 200, answer.text
            assert answer.headers["Content-Disposition"].startswith("attachment") and len(answer.result["prices"]) <= 3
            prices += answer.result["prices"]
            if answer.result["next"] is None:
                return answer.result["source"], answer.result["imports"], prices
            after = f"?after={answer.result['next']}"

    with serving():
        owner, guest = visitor(OWNER), visitor(GUEST)
        for number in (1, 4):
            assert confirm(owner, opened(owner, *(record(number + line) for line in range(3)))).status == 201
        assert confirm(owner, opened(owner, record(1, revision="2", close="100.5"))).status == 201
        assert confirm(guest, opened(guest, record(50), source=GUEST_SOURCE)).status == 201

        # An export holds every kept price of its source once, and nothing of anyone else or of a later import.
        asked = ask(owner)
        assert asked.status == 201, asked.text
        export = asked.result
        assert confirm(owner, opened(owner, record(20))).status == 201
        source, imports, prices = parts(owner, export)
        assert source == {"provider": "made_up", "purpose": "daily_prices", "rights_state": "confirmed"}
        assert [one["committed_count"] for one in imports] == [3, 3, 1]
        assert len({one["id"] for one in prices}) == len(prices) == 7
        assert sorted(one["payload"]["source_record_id"] for one in prices) == sorted(
            [f"record-{number}" for number in (1, 1, 2, 3, 4, 5, 6)])
        assert parts(owner, ask(owner, UNCONFIRMED).result)[1:] == ([], [])
        assert owner.send("GET", f"/privacy/requests/{export['request_id']}").result == export
        assert value("SELECT count(*) FROM runtime.audit_event WHERE use_case = 'privacy.export'") == "2"

        # A request waits for an import that is being kept, so that its rows cannot appear between two parts.
        with ThreadPoolExecutor(1) as pool:
            with held(made.client, made.admin_env, sql,
                      f"SELECT FROM ingest.source WHERE id = {SOURCE} FOR NO KEY UPDATE"):
                waits = pool.submit(ask, owner)
                wait_for(sql, "wait_event_type = 'Lock' AND usename = 'pip_api'")
                released = value("SELECT clock_timestamp()")
            late = waits.result(20)
        assert late.status == 201
        assert value(f"SELECT confirmed_at > '{released}' FROM privacy.request "
                     f"WHERE id = '{late.result['request_id']}'") == "t"

        # No one else can make it, see it or load it.
        refused(ask(owner, GUEST_SOURCE), 404, "not_available")
        refused(ask(owner, uid(999)), 404, "not_available")
        for address in (f"/privacy/requests/{export['request_id']}", f"/privacy/exports/{export['request_id']}"):
            refused(guest.send("GET", address), 404, "not_available")
            assert Browser().send("GET", address).status == 401
        page, owner.token = owner.token, "x"
        refused(ask(owner), 403, "page_expired")
        owner.token = page

        # An old password proof, an old code or one from the future asks for both again. Nothing is stored.
        before = value("SELECT count(*) FROM privacy.request")
        for name in ("password_verified_at", "code_verified_at"):
            for moment in ("- interval '5 minutes'", "+ interval '1 minute'"):
                fresh = ("created_at = now(), seen_at = now(), password_verified_at = now(), code_verified_at = now(), "
                         "expires_at = now() + interval '1 hour'")
                moved = fresh.replace(f"{name} = now()", f"{name} = now() {moment}")
                if "+" in moment:  # A session is never older than its proofs, so the whole session is ahead.
                    moved = moved.replace("created_at = now()", f"created_at = now() {moment}")
                    moved = moved.replace("seen_at = now()", f"seen_at = now() {moment}")
                force(f"UPDATE identity.session SET {moved} WHERE account_id = {OWNER}")
                refused(ask(owner), 403, "proof_needed")
                force(f"UPDATE identity.session SET {fresh} WHERE account_id = {OWNER}")
                owner = visitor(OWNER)
        assert value("SELECT count(*) FROM privacy.request") == before

        # The database keeps these rules by itself, also for a login that skips the checks of the app.
        def add(source):
            """Add a request directly and undo it. Return the code of a refusal."""
            with app.state.database_engine.connect() as connection:
                connection.exec_driver_sql("SELECT identity.bind_session(%s)", (made.tokens[OWNER].encode(),))
                try:
                    connection.exec_driver_sql("INSERT INTO privacy.request (kind, scope_token) VALUES ('export', %s)",
                                               (source.strip("'"),))
                except DBAPIError as error:
                    return error.orig.sqlstate

        assert [add(source) for source in (SOURCE, GUEST_SOURCE, uid(999))] == [None, "42501", "42501"]
        force("UPDATE identity.session SET password_verified_at = now() - interval '5 minutes' "
              f"WHERE account_id = {OWNER}")
        assert add(SOURCE) == "42501"
        force(f"UPDATE identity.session SET password_verified_at = created_at WHERE account_id = {OWNER}")
        assert add(SOURCE) is None and value("SELECT count(*) FROM privacy.request") == before
        everything = value("SELECT (SELECT count(*) FROM ingest.batch), (SELECT count(*) FROM ingest.preview_row), "
                           "(SELECT count(*) FROM runtime.mutation_key)")
        for table in ("ingest.preview_row", "ingest.batch", "runtime.mutation_key"):  # All are confirmed or still good.
            sql(f"SET ROLE pip_record_cleaner; DELETE FROM {table}")
        assert value("SELECT (SELECT count(*) FROM ingest.batch), (SELECT count(*) FROM ingest.preview_row), "
                     "(SELECT count(*) FROM runtime.mutation_key)") == everything

        # The handle ends after its day.
        assert value("SELECT bool_and(expires_at - confirmed_at BETWEEN '24 hours' AND '24 hours 1 second') "
                     "FROM privacy.request") == "t"
        force(f"UPDATE privacy.request SET expires_at = clock_timestamp() WHERE id = '{export['request_id']}'")
        refused(owner.send("GET", f"/privacy/exports/{export['request_id']}"), 404, "not_available")

        # A sweep removes an abandoned preview and old keys. A corrected, a new and a confirmed import stay.
        old, corrected, new = (opened(owner, record(number), record(number + 1)) for number in (30, 40, 50))
        done = opened(owner, record(60))
        assert confirm(owner, done).status == 201
        day = "interval '24 hours 1 minute'"
        for item in (old, corrected, done):
            force(f"UPDATE ingest.batch SET created_at = now() - {day} WHERE id = '{item['import_id']}'; "
                  f"UPDATE ingest.preview_row SET created_at = now() - {day} WHERE batch_id = '{item['import_id']}'")
        assert correct(owner, corrected, (2, None)).status == 200
        force("UPDATE runtime.mutation_key SET expires_at = now() WHERE receipt_ref = "
              f"(SELECT id FROM ingest.receipt WHERE batch_id = '{done['import_id']}')")
        keys, prices = int(value("SELECT count(*) FROM runtime.mutation_key")), kept()
        sql(f"UPDATE policy.control SET stopped = true WHERE owner_id = {OWNER}")
        engine = create_database_engine(WORKER_ROLE)
        for _ in range(3):
            runner.sweep(engine)
        refused(show(owner, old), 404, "not_available")
        assert value(f"SELECT count(*) FROM ingest.preview_row WHERE batch_id = '{old['import_id']}'") == "0"
        assert [show(owner, item).result["state"] for item in (corrected, new, done)] == [
            "preview", "preview", "confirmed"]
        assert int(value("SELECT count(*) FROM runtime.mutation_key")) == keys - 1 and kept() == prices
        # A repeat after its key was removed still finds the one receipt.
        assert confirm(owner, done).result["receipt"]["committed_count"] == 1 and kept() == prices

    # The tables keep their own rules, whoever writes.
    request = value("SELECT id FROM privacy.request LIMIT 1")
    assert_refused(made.client, made.admin_env, [
        (f"UPDATE privacy.request SET expires_at = 'infinity' WHERE id = '{request}'", "23514"),
        (insert("privacy.request", owner_id=OWNER, workspace_id=uid(3), actor_id=GUEST, kind="'export'",
                scope_token=SOURCE), "23503"),
        (insert("privacy.request", owner_id=OWNER, workspace_id=uid(3), actor_id=OWNER, kind="'other'",
                scope_token=SOURCE), "23514"),
    ])
