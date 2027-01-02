"""Import made-up price files through the real routes, with two owners and a disposable database."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import secrets
import sys
import time
from types import SimpleNamespace

from hypothesis import HealthCheck, Phase, example, given, settings, strategies as st
import pytest
from sqlalchemy import event

from app import file_import, journal, secret_store, sign_in
from app.__main__ import app
from app.price_file import HEADER, MAX_BYTES
from test_phase1_sign_in import SESSION, Browser, serving
from test_phase1_startup import DB_PORT, PATCHED_BIN, assert_refused, cluster, held, insert, run, uid, wait_for


GOOD = dict(zip(HEADER, ("TEST-1", "2026-12-29", "100.10", "101", "99.5", "100", "7", "INR", "raw",
                         "2026-12-29T18:30:00+05:30", "record-1", "1")))
OWNER, GUEST, HOME, GUEST_HOME = (uid(number) for number in range(1, 5))
SOURCE, GUEST_SOURCE, UNCONFIRMED, OTHER_PURPOSE, DUE = (uid(number) for number in range(11, 16))
JOURNAL = uid(99)


def price_file(*rows):
    return "\n".join([",".join(HEADER), *(",".join({**GOOD, **row}.values()) for row in rows), ""]).encode()


def record(number, **values):
    return {"listing_id": f"TEST-{number}", "source_record_id": f"record-{number}", **values}


# A few records in up to three revisions, so that made-up files often repeat and correct each other. A few lines
# contradict the others, with the price of another record, another day or another close.
LINES = st.tuples(st.integers(1, 3), st.integers(1, 3),
                  st.sampled_from(("", "", "", "", "", "", "listing", "day", "close")))
FILES = st.lists(st.lists(LINES, min_size=1, max_size=12), min_size=1, max_size=2)
# Later files that build on kept records: a newer revision, a late older one, a record that moves to another day, and a
# record that claims the price of another. Random files seldom reach these.
LATER = [[(1, 1, ""), (3, 2, "")], [(1, 2, ""), (3, 1, "")], [(1, 3, "day"), (2, 1, "listing")]]


def made_up_imports(cluster, monkeypatch, tmp_path):
    """Prepare two signed-in owners with sources, and give a test the means to import and to look."""
    _, api_env, migration_env, client, admin_env = cluster
    run(sys.executable, "-m", "alembic", "upgrade", "head", env=migration_env)

    def sql(statement):
        return run(*client, "-c", statement, env=admin_env)

    def value(statement):
        return sql(statement).stdout.strip()

    monkeypatch.setenv("PIP_PHASE1_DB_PORT", str(DB_PORT))
    for name in ("PIP_PHASE1_DB_PASSWORD", "PIP_PHASE1_SIGN_IN_PASSWORD"):
        monkeypatch.setenv(name, api_env[name])
    monkeypatch.setenv("HYPOTHESIS_STORAGE_DIRECTORY", str(tmp_path / "hypothesis"))  # Nothing stays in the project.
    monkeypatch.setattr(file_import, "IMPORTS_A_MINUTE", 1000)
    monkeypatch.setattr(sign_in, "REQUESTS_A_MINUTE", 1000)

    tokens = {OWNER: secrets.token_urlsafe(32), GUEST: secrets.token_urlsafe(32)}
    encoded = "$argon2id$v=19$m=65536,t=3,p=4$" + "A" * 22 + "$" + "A" * 43
    script = [insert("privacy.journal", id=JOURNAL)]
    for number, (person, home) in enumerate(((OWNER, HOME), (GUEST, GUEST_HOME)), 1):
        script += [
            insert("identity.account", id=person, login=f"'made.up{number}@gmail.com'",
                   password_hash=f"'{encoded}'", state="'active'"),
            insert("identity.workspace", id=home, owner_id=person, name="'Home'", state="'active'"),
            insert("identity.membership", id=uid(20 + number), owner_id=person, workspace_id=home,
                   principal_id=person, role="'owner'", state="'active'"),
            insert("policy.control", id=uid(30 + number), owner_id=person, workspace_id=home),
            insert("identity.session", id=uid(40 + number), account_id=person, membership_id=uid(20 + number),
                   token_hash=f"sha256('{tokens[person]}')", auth_level=2, generation=1, password_verified_at="now()",
                   code_verified_at="now()", seen_at="now()", expires_at="now() + interval '1 hour'"),
        ]
    for source, person, home, name, purpose, state, due in (
        (SOURCE, OWNER, HOME, "made_up", "daily_prices", "confirmed", "NULL"),
        (GUEST_SOURCE, GUEST, GUEST_HOME, "made_up", "daily_prices", "confirmed", "NULL"),
        (UNCONFIRMED, OWNER, HOME, "asked", "daily_prices", "unconfirmed", "NULL"),
        (OTHER_PURPOSE, OWNER, HOME, "made_up", "statements", "confirmed", "NULL"),
        (DUE, OWNER, HOME, "late", "daily_prices", "confirmed", "now()"),
    ):
        script.append(insert("ingest.source", id=source, owner_id=person, workspace_id=home, provider=f"'{name}'",
                             purpose=f"'{purpose}'", rights_state=f"'{state}'", review_due_at=due))
    run(*client, input_text=";\n".join(script) + ";", env=admin_env)

    def start_journal():
        """Give this laptop the checkpoint that the first setup makes."""
        secret_store.save(journal.LATEST, journal.text_of(journal.zero(JOURNAL.strip("'"))))

    def visitor(person):
        browser = Browser()
        browser.cookies[SESSION] = tokens[person]
        assert browser.send("GET", "/session").status == 200
        return browser

    def upload(browser, data, source=SOURCE, schema="eod-v1", **changed):
        address = f"/imports?source={source.strip(chr(39))}&schema={schema}"
        return browser.send("POST", address, raw=data, **{"Content_Type": "text/csv", **changed})

    def opened(browser, *rows, **options):
        answer = upload(browser, price_file(*rows), **options)
        assert (answer.status, answer.headers["ETag"]) == (201, '"1"'), answer.text
        return answer.result

    def counts(result):
        return {name: amount for name, amount in result["counts"].items() if amount}

    def show(browser, item, query=""):
        return browser.send("GET", f"/imports/{item['import_id']}{query}")

    def correct(browser, item, *changes, tag='"1"'):
        body = {"changes": [{"row": row, "values": values} for row, values in changes]}
        return browser.send("PATCH", f"/imports/{item['import_id']}/preview", body, If_Match=tag)

    def confirm(browser, item, revision=1, key=None):
        """Confirm with one key for each import and revision, unless the test gives another."""
        return browser.send("POST", f"/imports/{item['import_id']}/confirm", {"preview_revision": revision},
                            Idempotency_Key=key or sha256(f"{item['import_id']}/{revision}".encode()).hexdigest())

    def kept(where="true"):
        return int(value(f"SELECT count(*) FROM evidence.observation WHERE {where}"))

    def refused(answer, status, code):
        assert (answer.status, answer.error and answer.error["code"]) == (status, code), answer.text

    return SimpleNamespace(**locals())


@pytest.mark.parametrize("cluster", [PATCHED_BIN], indirect=True)
def test_import_preview_correct_and_confirm(cluster, monkeypatch, tmp_path, caplog):
    made = made_up_imports(cluster, monkeypatch, tmp_path)
    client, admin_env, sql, value, tokens, visitor, upload, opened, counts, show, correct, confirm, kept, refused = (
        getattr(made, name) for name in "client admin_env sql value tokens visitor upload opened counts show correct "
                                        "confirm kept refused".split())
    pool = ThreadPoolExecutor(4)
    try:
        with serving():
            owner, guest = visitor(OWNER), visitor(GUEST)

            # Nothing is read or stored without a session, a page token, allowed rights and the right kind of file.
            refused(upload(Browser(), price_file({})), 403, "page_expired")
            good_token, owner.token = owner.token, "x"
            refused(upload(owner, price_file({})), 403, "page_expired")
            owner.token = good_token
            for source in (UNCONFIRMED, OTHER_PURPOSE, DUE):
                refused(upload(owner, price_file({}), source=source), 403, "source_not_allowed")
            for source in (GUEST_SOURCE, uid(999)):
                refused(upload(owner, price_file({}), source=source), 404, "not_available")
            refused(upload(owner, price_file({}), schema="other"), 422, "invalid")
            refused(upload(owner, price_file({}), Content_Type="application/json"), 415, "csv_needed")
            for data in (b"", price_file(), b"PK\x03\x04 a zip or a workbook with macros \xff", b"a,b\n1,2\n"):
                refused(upload(owner, data), 422, "file_refused")
            assert value("SELECT count(*) FROM ingest.batch") == "0"
            # Only this one address takes more than an ordinary request.
            large = {"Content_Length": str(MAX_BYTES + 1)}
            refused(owner.send("POST", "/imports", raw=b"", **large), 413, "too_large")
            refused(owner.send("POST", "/auth/login", raw=b"", Content_Length=str(64 * 1024 + 1)), 413, "too_large")

            # A preview keeps no refused text, and shows equal content once and unequal content as a conflict.
            rows = [
                record(1), record(1), record(2), record(2, close="100.5"), record(3, close="=1+1"),
                record(4, close="100.00", available_at="2026-12-29T13:00:00Z"), record(4),
                record(5), record(5, source_record_id="record-5b"),  # Two records for one price.
                record(6), record(6, session_date="2026-12-28"),  # One record for two prices.
                record(7), record(7, revision="2", close="100.7"),
                record(8, available_at="2099-01-01T00:00:00Z"), record(9, available_at="2026-12-28T10:00:00Z"),
            ]
            item = opened(owner, *rows)
            assert item["receipt"] is None and item["state"] == "preview"
            assert counts(item) == {"ready": 4, "duplicate": 2, "conflict": 6, "refused": 3}
            page = show(owner, item)
            states = {row["row"]: row["state"] for row in page.result["rows"]}
            assert states == {
                2: "ready", 3: "duplicate", 4: "conflict", 5: "conflict", 6: "refused", 7: "ready", 8: "duplicate",
                9: "conflict", 10: "conflict", 11: "conflict", 12: "conflict", 13: "ready", 14: "ready",
                15: "refused", 16: "refused"}
            assert all((row["reason"] is None) == (row["state"] == "ready") for row in page.result["rows"])
            assert "=1+1" not in page.text and value(
                "SELECT count(*) FROM ingest.preview_row WHERE proposed::text || reason LIKE '%=1+1%'") == "0"
            assert [row["row"] for row in show(owner, item, "?state=refused").result["rows"]] == [6, 15, 16]
            assert kept() == 0

            # Another owner cannot tell this import from one that does not exist.
            nothing = {"import_id": uid(999).strip("'")}
            for asked in (item, nothing):
                refused(show(guest, asked), 404, "not_available")
                refused(correct(guest, asked, (2, None)), 404, "not_available")
                refused(confirm(guest, asked), 404, "not_available")

            # Open problems block the confirmation. Corrections need the current preview and valid values.
            refused(confirm(owner, item), 409, "rows_open")
            refused(correct(owner, item, (6, None), tag=None), 428, "tag_needed")
            refused(correct(owner, item, (6, None), tag='"2"'), 412, "preview_changed")
            refused(correct(owner, item, (6, None), (6, None)), 422, "invalid")
            refused(correct(owner, item, (99, None)), 422, "invalid")
            answer = correct(owner, item, (6, {**GOOD, **record(3, close="secret")}))
            refused(answer, 422, "invalid")
            assert "Line 6: close must be" in answer.text and "secret" not in answer.text
            refused(correct(owner, item, (6, {**GOOD, "close": 5})), 422, "invalid")
            refused(correct(owner, item, (6, {**GOOD, "secret": "5"})), 422, "invalid")
            assert show(owner, item).result["preview_revision"] == 1

            fixed = correct(owner, item, (6, {**GOOD, **record(3, close="100.3")}),
                            *((line, None) for line in (5, 10, 12, 15, 16)))
            assert (fixed.status, fixed.headers["ETag"]) == (200, '"2"')
            assert counts(fixed.result) == {"ready": 8, "duplicate": 2, "left_out": 5}
            refused(correct(owner, item, (6, None)), 412, "preview_changed")
            refused(confirm(owner, item), 409, "preview_changed")
            assert kept() == 0 and value("SELECT count(*) FROM ingest.receipt") == "0"

            # The same confirmation twice at once, then again later: one receipt and one set of prices.
            both = list(pool.map(lambda _: confirm(owner, item, 2), range(2)))
            assert [one.status for one in both] == [201, 201]
            assert both[0].result == both[1].result == confirm(owner, item, 2).result
            receipt = both[0].result["receipt"]
            assert receipt["committed_count"] == 8 and both[0].result["state"] == "confirmed"
            # The receipt and its one job are kept together. The database filled in whose work it is.
            assert value(f"""
                SELECT j.kind, j.state, j.principal_id = {OWNER}, j.input ->> 'receipt_id' = '{receipt["id"]}',
                       (j.authority_generation, j.privacy_generation) = (c.authority_generation, c.privacy_generation)
                FROM runtime.job AS j JOIN policy.control AS c ON c.workspace_id = j.workspace_id
                WHERE j.id = '{receipt["job_id"]}'""") == "import_summary|queued|t|t|t"
            assert value("SELECT count(*) FROM runtime.job") == value("SELECT count(*) FROM runtime.mutation_key") == "1"
            # A repeat needs a key too. The key of another confirmation is refused, before anything else is said.
            known = sha256(f"{item['import_id']}/2".encode()).hexdigest()
            for bad, status, code in ((None, 428, "key_needed"), ("short", 422, "invalid"), ("x" * 65, 422, "invalid")):
                refused(owner.send("POST", f"/imports/{item['import_id']}/confirm", {"preview_revision": 2},
                                   Idempotency_Key=bad), status, code)
            refused(confirm(owner, item, 1, key=known), 409, "key_used")
            # A repeat with a new key gets the same receipt, and from then on that key belongs to it too.
            assert confirm(owner, item, 2, key="another-key-of-mine").result == both[0].result
            assert value("SELECT count(DISTINCT receipt_ref) || '/' || count(*) FROM runtime.mutation_key") == "1/2"
            later = opened(owner, record(89))
            refused(confirm(owner, later, key="another-key-of-mine"), 409, "key_used")
            assert value("SELECT count(*) FROM ingest.receipt") == "1"
            assert counts(both[0].result) == {"committed": 8, "duplicate": 2, "left_out": 5}
            assert kept() == 8 and value("SELECT count(*) FROM ingest.receipt") == "1"
            assert kept("quality = 'unverified_corrected' AND source_item = 'record-3'") == 1
            assert kept("quality = 'unverified_corrected'") == 1
            assert value("""
                SELECT o.payload->>'close', p.payload->>'close', o.effective_at = '2026-12-29 00:00+05:30',
                       o.content_hash = sha256(convert_to(o.payload::text, 'UTF8'))
                FROM evidence.observation AS o JOIN evidence.observation AS p ON p.id = o.prior_id
            """) == "100.7|100|t|t"
            refused(correct(owner, item, (2, None), tag='"2"'), 412, "preview_changed")
            refused(confirm(owner, item, 1), 409, "preview_changed")

            # The same file again adds nothing and still gets its own receipt. The corrected line is a conflict only
            # when the file now says something else for it.
            again = opened(owner, record(1), record(4), record(7), record(7, revision="2", close="100.7"))
            assert counts(again) == {"duplicate": 4}
            assert confirm(owner, again).result["receipt"]["committed_count"] == 0 and kept() == 8
            changed = opened(owner, record(3), record(7, revision="3", close="100.8"),
                             record(1, session_date="2026-12-28", revision="2"),
                             record(2, source_record_id="record-2b"))
            states = [row["state"] for row in show(owner, changed).result["rows"]]
            assert states == ["conflict", "ready", "conflict", "conflict"]
            assert correct(owner, changed, (2, None), (4, None), (5, None)).status == 200
            assert confirm(owner, changed, 2).result["receipt"]["committed_count"] == 1
            older = opened(owner, record(20, revision="5"))
            assert confirm(owner, older).status == 201
            assert counts(opened(owner, record(20, revision="4"))) == {"conflict": 1}
            assert value("SELECT p.revision FROM evidence.observation AS o JOIN evidence.observation AS p "
                         "ON p.id = o.prior_id WHERE o.revision = 3") == "2"
            assert counts(opened(guest, record(1), source=GUEST_SOURCE)) == {"ready": 1}  # Owners stay apart.

            # Two imports of one price at once. One is kept and the other sees it.
            waiting = "wait_event_type = 'Lock' AND usename = 'pip_api'"
            pair = [opened(owner, record(30)), opened(owner, record(30, close="100.9"))]
            with held(client, admin_env, sql, f"SELECT FROM ingest.source WHERE id = {SOURCE} FOR UPDATE"):
                first = pool.submit(confirm, owner, pair[0])
                wait_for(sql, waiting)
                second = pool.submit(confirm, visitor(OWNER), pair[1])
                time.sleep(0.5)
            assert sorted((first.result(20).status, second.result(20).status)) == [201, 409]
            assert kept("source_item = 'record-30'") == 1

            # Two imports of two sources with one key at once. Both find the key unused and wait to write it. One is
            # kept, and the other leaves nothing behind. Then the same with a repeat of an import that is kept already.
            sql(insert("ingest.source", id=uid(60), owner_id=OWNER, workspace_id=HOME, provider="'second'",
                       purpose="'daily_prices'", rights_state="'confirmed'"))
            kept_already = opened(owner, record(92), source=uid(60))
            assert confirm(owner, kept_already).status == 201
            browsers, tables = (visitor(OWNER), visitor(OWNER)), ("runtime.job", "ingest.receipt")
            for number, second in enumerate((opened(owner, record(91), source=uid(60)), kept_already)):
                shared = opened(owner, record(90 + 4 * number)), second
                before = [int(value(f"SELECT count(*) FROM {table}")) for table in tables]
                with held(client, admin_env, sql,
                          "LOCK TABLE runtime.mutation_key IN SHARE MODE; SELECT pg_current_xact_id()"):
                    asked = [pool.submit(confirm, browser, one, key=f"one-key-for-two-files-{number}")
                             for browser, one in zip(browsers, shared)]
                    wait_for(sql, "pid = pg_backend_pid() AND 2 = (SELECT count(*) FROM pg_stat_activity AS w WHERE "
                                  "w.wait_event_type = 'Lock' AND w.wait_event = 'relation' AND w.usename = 'pip_api')")
                both = [one.result(20) for one in asked]
                assert sorted(one.status for one in both) == [201, 409]
                refused(next(one for one in both if one.status == 409), 409, "key_used")
                added = 1 if number == 0 else int(both[0].status == 201)
                assert [int(value(f"SELECT count(*) FROM {table}")) for table in tables] == [
                    one + added for one in before]

            # A correction and a confirmation at once: whichever is second finds that the preview has moved on.
            race = opened(owner, record(31))
            with held(client, admin_env, sql, f"SELECT FROM ingest.source WHERE id = {SOURCE} FOR UPDATE"):
                changing = pool.submit(correct, owner, race, (2, None))
                wait_for(sql, waiting)
                confirming = pool.submit(confirm, visitor(OWNER), race)
                time.sleep(0.5)
            assert (changing.result(20).status, confirming.result(20).status) in ((200, 409), (412, 201))

            # Rights that end or change after the preview stop the confirmation, and a repeat of an earlier one.
            pending = opened(owner, record(32))
            for change, back in (("rights_state = 'revoked'", "rights_state = 'confirmed'"),
                                 ("rights_revision = 2", "rights_revision = 1")):
                sql(f"UPDATE ingest.source SET {change} WHERE id = {SOURCE}")
                refused(confirm(owner, pending), 403, "source_not_allowed")
                refused(confirm(owner, item, 2), 403, "source_not_allowed")
                sql(f"UPDATE ingest.source SET {back} WHERE id = {SOURCE}")

            # A session that ends while the confirmation runs leaves nothing behind.
            def end_session(connection, cursor, statement, *_):
                if slow in statement:
                    time.sleep(2.2)

            def limit_session(interval):
                sql("SET session_replication_role = replica; UPDATE identity.session SET expires_at = "
                    f"clock_timestamp() + interval '{interval}' WHERE account_id = {OWNER}")

            before = kept()
            engine = app.state.database_engine
            event.listen(engine, "before_cursor_execute", end_session)
            try:
                for slow in ("INSERT INTO ingest.receipt", "INSERT INTO evidence.observation"):
                    limit_session("2 seconds")
                    refused(confirm(owner, pending), 401, "sign_in_needed")
            finally:
                event.remove(engine, "before_cursor_execute", end_session)
                limit_session("1 hour")
            assert kept() == before and show(owner, pending).result["state"] == "preview"

            # Rights that end while an import is written undo all of it, in every step that writes.
            def stored():
                return value("SELECT (SELECT count(*) FROM ingest.batch), (SELECT count(*) FROM ingest.preview_row), "
                             "(SELECT count(*) FROM ingest.receipt), (SELECT count(*) FROM evidence.observation), "
                             "(SELECT count(*) FROM runtime.audit_event), (SELECT count(*) FROM runtime.mutation_key)")

            before, audit = stored(), "INSERT INTO runtime.audit_event"
            event.listen(engine, "before_cursor_execute", end_session)
            try:
                for slow, step in (
                    (audit, lambda: upload(owner, price_file(record(33)))),
                    (audit, lambda: correct(owner, pending, (2, None))),
                    (audit, lambda: confirm(owner, pending)),
                    # A repeat writes only its new key.
                    ("INSERT INTO runtime.mutation_key", lambda: confirm(owner, item, 2, key="a-late-key-for-a-repeat")),
                ):
                    sql(f"UPDATE ingest.source SET review_due_at = clock_timestamp() + interval '2 seconds' "
                        f"WHERE id = {SOURCE}")
                    refused(step(), 403, "source_not_allowed")
            finally:
                event.remove(engine, "before_cursor_execute", end_session)
                sql(f"UPDATE ingest.source SET review_due_at = NULL WHERE id = {SOURCE}")
            assert stored() == before

            # The same when the step waits for the lock of another import until the rights have ended.
            for step in (lambda: upload(owner, price_file(record(33))), lambda: confirm(owner, pending)):
                sql(f"UPDATE ingest.source SET review_due_at = clock_timestamp() + interval '5 seconds' "
                    f"WHERE id = {SOURCE}")
                with held(client, admin_env, sql, f"SELECT FROM ingest.source WHERE id = {SOURCE} FOR NO KEY UPDATE"):
                    late = pool.submit(step)
                    wait_for(sql, waiting)
                    time.sleep(5.2)
                refused(late.result(20), 403, "source_not_allowed")
                sql(f"UPDATE ingest.source SET review_due_at = NULL WHERE id = {SOURCE}")
            assert stored() == before
            assert confirm(owner, pending).status == 201

            # A correction that lands between two reads of one answer never mixes two revisions.
            moving, once = opened(owner, record(34), record(35)), [True]

            def correct_between(connection, cursor, statement, *_):
                if "FROM ingest.batch" in statement and once:
                    once.pop()
                    assert pool.submit(correct, visitor(OWNER), moving, (2, None)).result(20).status == 200

            event.listen(engine, "after_cursor_execute", correct_between)
            try:
                seen = show(owner, moving).result
            finally:
                event.remove(engine, "after_cursor_execute", correct_between)
            assert seen["preview_revision"] == 2 and counts(seen) == {"ready": 1, "left_out": 1}
            assert [row["state"] for row in seen["rows"]] == ["left_out", "ready"]

            # One upload counts once for the session and once for the imports of its workspace.
            monkeypatch.setattr(sign_in, "_requests", type(sign_in._requests)())
            monkeypatch.setattr(sign_in, "time", type("Clock", (), {"monotonic": staticmethod(lambda: 300.0)}))
            opened(owner, record(36))
            assert sorted(sign_in._requests.values()) == [1, 1]
            monkeypatch.setattr(sign_in, "time", time)

            # Whatever the files say, a repeat adds nothing, and what is kept never changes and stays in order.
            seen, tried = dict.fromkeys(("ready", "duplicate", "conflict", "newer"), 0), []

            def evidence(name):
                return json.loads(value(
                    "SELECT COALESCE(jsonb_agg(to_jsonb(o) ORDER BY source_item, revision), '[]') "
                    f"FROM evidence.observation AS o WHERE source_item LIKE '{name}-%'"))

            def bring_in(data):
                item = upload(owner, data).result
                first, revision = {**dict.fromkeys(seen, 0), **counts(item)}, 1
                clashes = [(row["row"], None) for row in show(owner, item, "?state=conflict").result["rows"]]
                if clashes:
                    assert correct(owner, item, *clashes).status == 200
                    revision = 2
                done = confirm(owner, item, revision)
                assert done.status == 201, done.text
                assert done.result["receipt"]["committed_count"] == first["ready"]
                return first

            # Each set takes seconds, so there are few, and a failing one is shown as it is and not made smaller.
            @settings(max_examples=7, deadline=None, database=None, derandomize=True,
                      phases=[Phase.explicit, Phase.generate], suppress_health_check=list(HealthCheck))
            @given(FILES)
            @example(LATER)
            def replay(files):
                tried.append(files)
                name, before = f"set{len(tried)}", []
                for lines in files:
                    data = price_file(*(record(0, source_record_id=f"{name}-{number}", revision=str(revision),
                                               listing_id=f"{name}-{number + (odd == 'listing')}",
                                               session_date="2026-12-28" if odd == "day" else "2026-12-29",
                                               close="100.5" if odd == "close" else "100")
                                        for number, revision, odd in lines))
                    first = bring_in(data)
                    after = evidence(name)
                    assert len(after) == len(before) + first["ready"] and all(row in after for row in before)
                    again = bring_in(data)
                    assert again == {**first, "ready": 0, "duplicate": first["ready"] + first["duplicate"]}
                    assert evidence(name) == after
                    newest, prices = {}, {}
                    for row in after:
                        earlier = newest.get(row["source_item"])
                        assert row["prior_id"] == (earlier and earlier["id"])
                        price = row["subject_key"], row["effective_at"]
                        assert prices.setdefault(price, row["source_item"]) == row["source_item"]
                        assert earlier is None or price == (earlier["subject_key"], earlier["effective_at"])
                        newest[row["source_item"]] = row
                    before = after
                    for state in ("ready", "duplicate", "conflict"):
                        seen[state] += first[state]
                    seen["newer"] += sum(row["prior_id"] is not None for row in after)

            replay()
            print(f"replay: {len(tried)} sets, {seen}")
            assert all(seen.values())  # The made-up files reached every outcome.

            # Pages follow one revision, and the largest and the worst file both finish in reasonable time.
            many = opened(owner, *(record(number) for number in range(1000, 1150)))
            page = show(owner, many).result
            assert len(page["rows"]) == 100 and page["next"] == "1-101"
            rest = show(owner, many, f"?after={page['next']}").result
            assert len(rest["rows"]) == 50 and rest["next"] is None
            assert correct(owner, many, (2, None)).status == 200
            refused(show(owner, many, f"?after={page['next']}"), 409, "preview_changed")
            for name, extra in (("good", {}), ("bad", {"close": "bad"})):
                data = price_file(*(record(number, **extra) for number in range(100_000, 150_000)))
                started = time.perf_counter()
                full = upload(owner, data)
                read = time.perf_counter()
                assert full.status == 201, full.text
                paged = show(owner, full.result)
                shown = time.perf_counter()
                done = confirm(owner, full.result)
                finished = time.perf_counter()
                print(f"{name}: upload {read - started:.1f} s, page {shown - read:.1f} s, "
                      f"confirm {finished - shown:.1f} s")
                assert paged.status == 200 and done.status == (201 if name == "good" else 409)
                assert finished - started < 60

            # The fourth import within a minute waits.
            monkeypatch.setattr(file_import, "IMPORTS_A_MINUTE", 3)
            monkeypatch.setattr(sign_in, "_requests", type(sign_in._requests)())
            monkeypatch.setattr(sign_in, "time", type("Clock", (), {"monotonic": staticmethod(lambda: 600.0)}))
            assert [upload(guest, price_file({}), source=GUEST_SOURCE).status for _ in range(4)] == [201, 201, 201, 429]

        # The tables keep their own rules, whoever writes.
        scope = {"owner_id": OWNER, "workspace_id": HOME}
        batch, row, observed = (value(f"SELECT id FROM {table} WHERE {where} LIMIT 1") for table, where in (
            ("ingest.batch", f"state = 'preview' AND owner_id = {OWNER} AND preview_revision = 2"),
            ("ingest.preview_row", "receipt_id IS NOT NULL"), ("evidence.observation", "true")))
        receipt = value("SELECT id FROM ingest.receipt LIMIT 1")
        final = value("SELECT batch_id FROM ingest.receipt LIMIT 1")
        digest = "sha256('x')"
        no_change = value("SELECT id FROM ingest.preview_row WHERE receipt_id IS NULL AND state = 'proposed' LIMIT 1")
        assert_refused(client, admin_env, [
            (f"UPDATE ingest.batch SET preview_revision = 1 WHERE id = '{batch}'", "23514"),
            (f"UPDATE ingest.batch SET input_hash = {digest} WHERE id = '{batch}'", "23514"),
            (f"UPDATE ingest.batch SET preview_revision = 9 WHERE id = '{final}'", "23514"),
            (f"UPDATE ingest.preview_row SET receipt_id = NULL WHERE id = '{row}'", "23514"),
            (f"UPDATE ingest.preview_row SET proposed = '{{\"a\": 1}}' WHERE id = '{no_change}'", "23514"),
            (f"UPDATE ingest.receipt SET committed_count = 0 WHERE id = '{receipt}'", "23514"),
            (f"UPDATE evidence.observation SET payload = '{{}}' WHERE id = '{observed}'", "23514"),
            (f"UPDATE ingest.preview_row SET receipt_id = '{receipt}' WHERE batch_id = '{batch}' "
             "AND state = 'proposed'", "23503"),
            # Another version of a line that is already used cannot be used too.
            ("INSERT INTO ingest.preview_row (owner_id, workspace_id, batch_id, row_no, revision, proposed, state) "
             "SELECT owner_id, workspace_id, batch_id, row_no, 9, proposed, state FROM ingest.preview_row "
             f"WHERE id = '{row}'; UPDATE ingest.preview_row SET receipt_id = (SELECT receipt_id "
             f"FROM ingest.preview_row WHERE id = '{row}') WHERE revision = 9", "23505"),
            (insert("ingest.receipt", **scope, batch_id=f"'{final}'", selection_hash=digest, committed_count=0,
                    preview_revision=f"(SELECT preview_revision FROM ingest.receipt WHERE id = '{receipt}')"), "23505"),
            (insert("ingest.receipt", owner_id=GUEST, workspace_id=GUEST_HOME, batch_id=f"'{final}'",
                    selection_hash=digest, committed_count=0, preview_revision=9), "23503"),
            (insert("ingest.preview_row", **scope, batch_id=f"'{batch}'", row_no=1, revision=9, proposed="'{}'",
                    state="'proposed'"), "23514"),
            (insert("ingest.preview_row", **scope, batch_id=f"'{batch}'", row_no=1, revision=9, proposed="'{}'",
                    state="'refused'"), "23514"),
        ])
        artifact = {**scope, "id": uid(70), "source_id": UNCONFIRMED, "object_ref": uid(71), "content_hash": digest,
                    "byte_count": 1, "media_type": "'text/csv'", "state": "'staged'", "received_at": "now()"}
        assert_refused(client, admin_env, [
            (insert("ingest.artifact", **artifact) + ";\n" + insert(
                "ingest.batch", **scope, source_id=SOURCE, artifact_id=uid(70), rights_revision=1, input_hash=digest,
                actor_id=OWNER, domain="'market'", schema_version="'eod-v1'", parser_version="'x'"), "23503"),
        ])

        # The API login writes only for the owner it is bound to and cannot touch what is final.
        bind = f"SET ROLE pip_api; SELECT identity.bind_session('{tokens[OWNER]}')"
        assert_refused(client, admin_env, [
            (f"{bind}; {insert('ingest.preview_row', owner_id=GUEST, workspace_id=GUEST_HOME, batch_id=uid(1), row_no=1, revision=1, proposed=chr(39) + '{}' + chr(39), state=chr(39) + 'left_out' + chr(39))}", "42501"),
            (f"{bind}; UPDATE ingest.source SET id = gen_random_uuid()", "42501"),
            (f"{bind}; UPDATE ingest.source SET rights_state = 'confirmed'", "42501"),
            (f"{bind}; UPDATE evidence.observation SET payload = '{{}}'", "42501"),
            (f"{bind}; DELETE FROM ingest.receipt", "42501"),
            (f"{bind}; SELECT 1 FROM ingest.artifact", "42501"),
        ])
        assert value("SET ROLE pip_api; SELECT count(*) FROM ingest.batch") .endswith("0")

        events = value("SELECT string_agg(DISTINCT use_case, ' ' ORDER BY use_case) FROM runtime.audit_event")
        assert events == "ingest.confirm ingest.correct ingest.preview"
        log = (tmp_path / "postgres.log").read_text(encoding="utf-8", errors="replace") + caplog.text
        assert [text for text in ("TEST-", "record-", *tokens.values()) if text in log] == []
    finally:
        pool.shutdown()
