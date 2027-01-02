"""Sign in through the real routes, with made-up people and a disposable database."""

from base64 import b32encode
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
import http.client
from http.cookies import SimpleCookie
import json
import secrets
import sys
from threading import Barrier, Thread
import time
from types import SimpleNamespace
from uuid import uuid4

from argon2 import PasswordHasher
import pytest
from sqlalchemy import event
from sqlalchemy.exc import DBAPIError
import uvicorn

from app import credentials, identity_store, secret_store, setup, sign_in
from app.__main__ import app
from app.database import SETUP_ROLE, SIGN_IN_ROLE, create_database_engine
from app.identity_store import call
from test_phase1_startup import API_PORT, DB_PORT, PATCHED_BIN, assert_port_closed, cluster, held, run, wait_for


ORIGIN = f"http://127.0.0.1:{API_PORT}"
SESSION, PRE_SESSION = sign_in.SESSION, sign_in.PRE_SESSION
WRONG = {"code": "sign_in_failed", "safe_message": "These sign-in details are not right.", "fields": [],
         "retryable": False}


@contextmanager
def serving():
    """Run the real app in this process, so its secrets go to Windows under a test name."""
    assert_port_closed(API_PORT)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=API_PORT, access_log=False,
                                           proxy_headers=False, log_config=None))
    thread = Thread(target=server.run)
    thread.start()
    try:
        while not server.started:
            assert thread.is_alive(), "The app did not start."
            time.sleep(0.05)
        yield
    finally:
        server.should_exit = True
        thread.join(20)
        assert_port_closed(API_PORT)


class Browser:
    """Keep cookies and the page token as a browser page does."""

    def __init__(self):
        self.cookies, self.flags, self.token, self.challenge = {}, {}, "", "x" * 43

    def send(self, method, path, body=None, raw=None, sized=True, **changed):
        headers = {
            "Origin": ORIGIN, "Content-Type": "application/json", sign_in.TOKEN_HEADER: self.token,
            "Cookie": "; ".join(f"{name}={value}" for name, value in self.cookies.items()),
        }
        headers |= {name.replace("_", "-"): value for name, value in changed.items()}
        headers = {name: value for name, value in headers.items() if value is not None}
        connection = http.client.HTTPConnection("127.0.0.1", API_PORT, timeout=40)
        try:
            if sized:
                connection.request(method, f"/v1{path}", raw if body is None else json.dumps(body), headers)
            else:  # The library always adds a length, so this writes the request without one.
                connection.putrequest(method, f"/v1{path}")
                for name, value in headers.items():
                    connection.putheader(name, value)
                connection.endheaders()
            response = connection.getresponse()
            text = response.read().decode()
        finally:
            connection.close()
        assert response.getheader("Cache-Control") == "no-store"
        assert response.getheader("Content-Security-Policy") == "default-src 'none'; frame-ancestors 'none'"
        assert response.getheader("X-Content-Type-Options") == "nosniff"
        for line in response.headers.get_all("Set-Cookie") or []:
            for name, cookie in SimpleCookie(line).items():
                self.flags[name] = {key: value for key, value in cookie.items() if value}
                if cookie["max-age"] == "0":
                    self.cookies.pop(name, None)
                else:
                    self.cookies[name] = cookie.value
        self.token = response.getheader(sign_in.TOKEN_HEADER, self.token)
        answer = json.loads(text) if text else {}
        return SimpleNamespace(status=response.status, text=text, headers=response.headers,
                               error=answer.get("error"), result=answer.get("result"))


@pytest.mark.parametrize("cluster", [PATCHED_BIN], indirect=True)
def test_sign_in_through_the_routes(cluster, monkeypatch, tmp_path, caplog):
    _, api_env, migration_env, client, admin_env = cluster
    run(sys.executable, "-m", "alembic", "upgrade", "head", env=migration_env)

    def sql(statement, *, check=True):
        return run(*client, "-v", "VERBOSITY=verbose", "-c", statement, env=admin_env, check=check)

    def force(statement):
        """Change a row in a way that the tables refuse, to stand for time that has passed."""
        sql(f"SET session_replication_role = replica; {statement}")

    setup_password = secrets.token_hex(32)
    run(*client, input_text=f"ALTER ROLE pip_setup PASSWORD '{setup_password}'", env=admin_env)
    monkeypatch.setenv("PIP_PHASE1_SETUP_PASSWORD", setup_password)
    monkeypatch.setenv("PIP_PHASE1_DB_PORT", str(DB_PORT))
    for name in ("PIP_PHASE1_DB_PASSWORD", "PIP_PHASE1_SIGN_IN_PASSWORD"):
        monkeypatch.setenv(name, api_env[name])

    monkeypatch.setattr(secret_store, "PREFIX", f"PIP test {secrets.token_hex(4)}")
    saved, save = set(), secret_store.save
    monkeypatch.setattr(secret_store, "save", lambda name, secret: (saved.add(name), save(name, secret)))
    sent = []  # Every private value that went through the routes. None may reach a log.

    def step_now():
        """Return the current step with at least 8 seconds of it left."""
        if time.time() % 30 > 22:
            time.sleep(30.2 - time.time() % 30)
        return int(time.time()) // 30

    def code(person, ago=0):
        return credentials._authenticator_code(person.secret, step_now() - ago)

    def new_person(login):
        person = SimpleNamespace(login=login, password=f"a made-up phrase for {login}", secret=secrets.token_bytes(20),
                                 reference=uuid4())
        secret_store.save(f"authenticator/{person.reference}", person.secret)
        person.hash = credentials.hash_password(person.password)
        sent.extend((login, person.password, b32encode(person.secret).decode(), person.secret.hex()))
        return person

    quick = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
    setup_engine, engine = create_database_engine(SETUP_ROLE), create_database_engine(SIGN_IN_ROLE)
    pool = ThreadPoolExecutor(8)
    try:
        owner, guest = new_person("ownerone@gmail.com"), new_person("guest@gmail.com")
        call(setup_engine, "start_journal", uuid4())
        call(setup_engine, "create_first_owner", setup._proof(setup.new_setup_secret(setup_engine)), owner.login,
             owner.hash, owner.reference, step_now(), [quick.hash(str(number)) for number in range(10)],
             datetime.now(UTC) + timedelta(minutes=1))
        home = sql("SELECT id FROM identity.workspace").stdout.strip()
        guest_id, guest_home = uuid4(), uuid4()
        run(*client, env=admin_env, input_text=f"""
            INSERT INTO identity.account (id, login, password_hash, state)
                VALUES ('{guest_id}', '{guest.login}', '{guest.hash}', 'active');
            INSERT INTO identity.workspace (id, owner_id, name, state)
                VALUES ('{guest_home}', '{guest_id}', 'Guest', 'active');
            INSERT INTO identity.membership (id, owner_id, workspace_id, principal_id, role, state)
                VALUES (gen_random_uuid(), '{guest_id}', '{guest_home}', '{guest_id}', 'owner', 'active');
            INSERT INTO policy.control (id, owner_id, workspace_id)
                VALUES (gen_random_uuid(), '{guest_id}', '{guest_home}');
            INSERT INTO identity.factor (id, account_id, kind, secret_ref, last_step)
                VALUES (gen_random_uuid(), '{guest_id}', 'totp', '{guest.reference}', 0);
        """)

        def count(table, where="true"):
            return int(sql(f"SELECT count(*) FROM {table} WHERE {where}").stdout)

        def failures():
            return count("identity.auth_failure")

        def live():
            return count("identity.session", "revoked_at IS NULL")

        def fresh():
            """Forget the counted tries, the used codes and every session."""
            sql("TRUNCATE identity.auth_failure")
            force("DELETE FROM identity.session; DELETE FROM identity.challenge; "
                  "UPDATE identity.factor SET last_step = 0 WHERE kind = 'totp'")

        def last_used(ago):
            """Move every session an hour back, last used this long ago."""
            moved = ", ".join(f"{name} = {name} - interval '1 hour'" for name in (
                "created_at", "password_verified_at", "code_verified_at", "expires_at"))
            force(f"UPDATE identity.session SET {moved}, seen_at = now() - interval '{ago}'")

        def page(browser=None):
            browser = browser or Browser()
            assert browser.send("GET", "/session").status in (200, 401)
            return browser

        def login(browser, person=owner, **changes):
            body = {"email": person.login, "password": person.password, **changes}
            answer = browser.send("POST", "/auth/login", body)
            browser.challenge = (answer.result or {}).get("challenge", "x" * 43)
            sent.extend((browser.challenge, browser.token, *browser.cookies.values()))
            return answer

        def verify(browser, proof, **changes):
            answer = browser.send("POST", "/auth/verify", {"challenge": browser.challenge, "code": proof, **changes})
            sent.extend(browser.cookies.values())
            return answer

        def signed_in(person=owner, browser=None):
            browser = browser or Browser()
            old = browser.cookies.get(SESSION)
            browser.cookies.pop(SESSION, None)
            page(browser)
            if old:
                browser.cookies[SESSION] = old
            force("UPDATE identity.factor SET last_step = 0 WHERE kind = 'totp'")
            assert login(browser, person).status == 200
            assert verify(browser, code(person)).status == 200
            return browser

        with serving():
            # A page without a session gets only what it needs to sign in.
            browser = Browser()
            answer = browser.send("GET", "/session")
            assert (answer.status, answer.error["code"], answer.result) == (401, "sign_in_needed", None)
            strict = {"path": "/", "secure": True, "httponly": True, "samesite": "strict"}
            assert browser.flags == {PRE_SESSION: strict} and len(browser.token) == 64
            kept = dict(browser.cookies)
            assert page(browser).cookies == kept  # Two open pages can share one.

            # A request from anywhere else is stopped before a try is counted, and nothing sent comes back.
            good = {"email": owner.login, "password": owner.password}
            other = page()
            # Opening the address from another site or port cannot replace the cookie of a page that is signing in.
            for place in ("cross-site", "same-site"):
                answer = browser.send("GET", "/session", Cookie="", Sec_Fetch_Site=place)
                assert (answer.status, answer.error["code"]) == (403, "wrong_origin") and browser.cookies == kept
            assert browser.send("GET", "/session", Sec_Fetch_Site="same-origin").status == 401
            for status, error, changed in (
                (403, "wrong_origin", {"Origin": None}), (403, "wrong_origin", {"Origin": "null"}),
                (403, "wrong_origin", {"Origin": "http://127.0.0.1:3000"}),
                (403, "wrong_origin", {"Origin": f"http://localhost:{API_PORT}"}),
                (400, "wrong_host", {"Host": f"localhost:{API_PORT}"}),
                *((403, "page_expired", {sign_in.TOKEN_HEADER: token}) for token in ("", "\xe9", other.token)),
                (403, "page_expired", {"Cookie": ""}),
                (422, "invalid", {"Content-Type": "text/plain"}),
            ):
                answer = browser.send("POST", "/auth/login", good, **changed)
                assert (answer.status, answer.error["code"]) == (status, error), changed
                assert owner.password not in answer.text and owner.login not in answer.text
            for body, fields in (
                ({**good, "role": owner.password}, []), ({**good, owner.password: 1}, []),
                ({"password": owner.password}, ["email"]), ({**good, "password": [owner.password]}, ["password"]),
                ({**good, "password": "x" * 4097}, ["password"]), ([owner.password], ["body"]),
            ):
                answer = browser.send("POST", "/auth/login", body)
                assert (answer.status, answer.error["fields"]) == (422, fields), answer.text
                assert owner.password not in answer.text
            assert browser.send("POST", "/auth/login", raw=f'{{"password": "{owner.password}"').status == 422
            assert browser.send("POST", "/auth/login", raw="x" * (64 * 1024 + 1)).status == 413
            assert browser.send("POST", "/auth/login", raw=iter([b"{}"])).status == 411
            for path in ("/auth/login", "/auth/verify"):
                answer = browser.send("POST", path, sized=False)
                assert (answer.status, answer.error["code"]) == (411, "length_needed")
            assert (browser.send("GET", "/auth/login").status, browser.send("GET", "/nothing").status) == (405, 404)
            assert failures() == 0 and count("identity.challenge") == 0

            # Every wrong start gets the same answer and counts once.
            force(f"UPDATE identity.account SET state = 'disabled' WHERE id = '{guest_id}'")
            answers = [
                login(browser, email="nobody@gmail.com"), login(browser, password="a wrong phrase, long enough"),
                login(browser, guest), login(browser, email="owner+one@gmail.com"), login(browser, password="short"),
            ]
            assert [(one.status, one.error) for one in answers] == [(401, WRONG)] * 5
            assert len({tuple(sorted(name for name in one.headers)) for one in answers}) == 1
            assert failures() == 5 and count("identity.challenge") == 0
            force(f"UPDATE identity.account SET state = 'active' WHERE id = '{guest_id}'")

            # The sixth try is refused with the right password too, for this account and for any other.
            for person in (owner, guest):
                answer = login(browser, person)
                assert (answer.status, answer.error["code"]) == (429, "too_many_tries")
                assert answer.headers["Retry-After"] == "900"
            assert failures() == 5

        # A restart changes the page key and keeps the count.
        monkeypatch.setattr(sign_in, "_token_key", secrets.token_bytes(32))
        with serving():
            assert login(browser).status == 403
            assert login(page(browser)).status == 429
            sql("UPDATE identity.auth_failure SET created_at = created_at - interval '15 minutes'")
            assert login(browser).status == 200
            # The limit cannot last for years because the clock was wrong once.
            sql("""INSERT INTO identity.auth_failure (created_at, login_key, source_key)
                   SELECT now() + interval '2 years', sha256('a'), sha256('b') FROM generate_series(1, 9)""")
            assert login(browser).status == 200 and failures() == 0

            # Wrong codes count together with wrong passwords. A right password clears only its own try.
            fresh()
            assert [login(browser, password="a wrong phrase, long enough").status for _ in range(3)] == [401] * 3
            assert login(browser).status == 200 and failures() == 3
            for proof in ("000000" if code(owner) != "000000" else "000001", code(owner, ago=2)):
                answer = verify(browser, proof)
                assert (answer.status, answer.error) == (401, WRONG)
            assert failures() == 5 and verify(browser, code(owner)).status == 429
            assert login(browser).status == 429 and live() == 0  # A new challenge brings no new tries.
            # Five tries use up a challenge, whatever happens to the other counts.
            sql("TRUNCATE identity.auth_failure")
            sql("UPDATE identity.challenge SET tries = 5")
            assert verify(browser, code(owner)).status == 401 and live() == 0

            # The code belongs to one challenge, one page and one use.
            fresh()
            stranger = page()
            assert login(browser).status == 200
            assert verify(stranger, code(owner), challenge=browser.challenge).status == 401
            assert verify(browser, code(owner), challenge="y" * 43).status == 401
            assert verify(browser, code(guest)).status == 401
            assert count("identity.challenge", "tries = 1") == 1  # Only a try from its own page counts on it.
            force("UPDATE identity.challenge SET created_at = now() - interval '6 minutes', "
                  "expires_at = now() - interval '1 minute'")
            assert verify(browser, code(owner)).status == 401 and live() == 0
            fresh()
            assert login(browser).status == 200
            started_before = dict(browser.cookies)
            proof = code(owner)
            answer = verify(browser, proof)
            assert (answer.status, answer.result) == (200, {"signed_in": True})
            assert set(browser.cookies) == {SESSION} and browser.flags[SESSION] == strict
            assert failures() == 0 and live() == 1
            assert count("identity.session", "expires_at - created_at BETWEEN interval '11:59' AND interval '12:00' "
                                             "AND prior_id IS NULL AND auth_level = 2") == 1
            again = Browser()
            again.cookies, again.token, again.challenge = started_before, stranger.token, browser.challenge
            assert verify(page(again), proof).status == 401  # The challenge is used.
            assert login(again).status == 200
            assert verify(again, proof).status == 401 and verify(again, code(owner, ago=1)).status == 401
            assert live() == 1

            # The session opens only its own workspace and needs its page token to change anything.
            answer = page(browser).send("GET", "/session")
            assert (answer.status, answer.result) == (200, {"workspace_id": home})
            assert signed_in(guest).send("GET", "/session").result == {"workspace_id": str(guest_home)}
            token, browser.token = browser.token, page().token
            assert browser.send("POST", "/auth/logout").status == 403 and live() == 2
            browser.token = token
            assert browser.send("POST", "/auth/logout", Origin="http://127.0.0.1:3000").status == 403 and live() == 2
            left = dict(browser.cookies)
            assert browser.send("POST", "/auth/logout").status == 204
            assert browser.cookies == {} and live() == 1
            browser.cookies = left
            assert browser.send("POST", "/auth/logout", sized=False).status == 204  # Doing it twice is harmless.
            assert browser.send("GET", "/session").status == 401
            events = sql("SELECT use_case, count(*), count(DISTINCT correlation_id) FROM runtime.audit_event "
                         "WHERE actor_kind = 'account' GROUP BY use_case ORDER BY use_case").stdout.split()
            assert events == ["identity.sign_in|2|2", "identity.sign_out|1|1"]

            # Automation starts stopped. Starting it needs the current setting and both proofs of the last five
            # minutes. A stop needs neither, and it ends the authority of earlier work.
            def change(browser, stopped, tag=None):
                answer = browser.send("PATCH", "/controls/automation", {"stopped": stopped}, If_Match=tag)
                return answer.status, (answer.error or {}).get("code") or answer.result["stopped"]

            def tag_of(browser):
                answer = browser.send("GET", "/controls/automation")
                assert answer.headers["ETag"] == f'"{answer.result["revision"]}"'
                return answer.headers["ETag"]

            def switch(place=home):
                return sql("SELECT stopped, kill_generation, authority_generation, revision FROM policy.control "
                           f"WHERE workspace_id = '{place}'").stdout.strip()

            fresh()
            assert Browser().send("GET", "/controls/automation").status == 401
            browser, visitor = signed_in(), signed_in(guest)
            assert switch() == switch(guest_home) == "t|1|1|1"
            tag = tag_of(browser)
            assert change(browser, False) == (428, "tag_needed")
            assert change(browser, False, '"9"') == change(browser, False, "x") == (412, "setting_changed")
            token, browser.token = browser.token, visitor.token
            assert change(browser, False, tag) == (403, "page_expired")
            browser.token = token
            together = [Browser(), Browser()]
            for one in together:
                one.cookies, one.token = dict(browser.cookies), browser.token
            assert sorted(pool.map(lambda one: change(one, False, tag), together), key=str) == [
                (200, False), (412, "setting_changed")]
            assert switch() == "f|1|1|2" and change(browser, False, tag_of(browser)) == (200, False)
            assert switch() == "f|1|1|2"
            for _ in range(2):  # A second stop changes nothing.
                assert change(browser, True) == (200, True) and switch() == "t|2|2|3"
            assert switch(guest_home) == "t|1|1|1"

            # Either proof can be too old, or later than a clock that was set back. The same page then signs in again.
            tag = tag_of(browser)

            def proved(password, code):
                """Move the proofs of every session by these seconds. The session starts at the code, as always."""
                force(f"UPDATE identity.session SET expires_at = now() + interval '10 hours', "
                      f"password_verified_at = now() + interval '{password} seconds', "
                      f"code_verified_at = now() + interval '{code} seconds', "
                      f"created_at = now() + interval '{code} seconds'")

            for moved in ((-301, -2), (-301, -301), (-2, 60)):
                proved(*moved)
                token = browser.token
                assert change(browser, False, tag) == (403, "proof_needed") and browser.token != token
                browser.cookies.pop(PRE_SESSION)
                browser.token = token
            proved(-3600, -3600)
            assert change(browser, True) == (200, True) and switch() == "t|2|2|3"
            assert change(browser, False, tag) == (403, "proof_needed")
            force("UPDATE identity.factor SET last_step = 0 WHERE kind = 'totp'")
            assert login(browser).status == 200 and verify(browser, code(owner)).status == 200
            assert count("identity.session", "prior_id IS NOT NULL") == 1
            assert change(browser, False, tag) == (200, False) and switch() == "f|2|2|4"

            # A wrong clock keeps automation from starting, but not from stopping. An ended session does neither.
            force("UPDATE identity.factor SET last_step = 99999999999 WHERE kind = 'totp'")
            assert change(browser, True) == (200, True)
            assert change(browser, False, tag_of(browser)) == (503, "clock_wrong") and switch() == "t|3|3|5"
            force("UPDATE identity.factor SET last_step = 0 WHERE kind = 'totp'")
            force("UPDATE identity.session SET seen_at = now() - interval '30 minutes'")
            assert change(browser, False, '"5"') == (401, "sign_in_needed") == change(browser, True)
            assert switch() == "t|3|3|5"

            # Use moves the idle limit, but never brings back a session that has passed it.
            fresh()
            browser = signed_in()
            last_used("2 minutes")
            assert browser.send("GET", "/session").status == 200
            assert count("identity.session", "seen_at > now() - interval '30 seconds'") == 1
            last_used("30 minutes")
            assert browser.send("GET", "/session").status == 401
            assert count("identity.session", "seen_at > now() - interval '29 minutes'") == 0
            force("UPDATE identity.session SET seen_at = now() - interval '2 minutes', expires_at = now()")
            assert browser.send("GET", "/session").status == 401
            force("UPDATE identity.session SET expires_at = now() + interval '1 hour'")
            assert browser.send("GET", "/session").status == 200
            force("UPDATE identity.account SET credential_generation = 2")
            assert browser.send("GET", "/session").status == 401
            force("UPDATE identity.account SET credential_generation = 1")

            # A session that ends between the bind and the read gives nothing, so the answer is to sign in.
            fresh()
            browser = signed_in()
            force("UPDATE identity.session SET expires_at = clock_timestamp() + interval '2 seconds'")
            reading, reads = app.state.database_engine, []

            def slow_read(connection, cursor, statement, *_):
                if "scope_workspace" in statement:
                    reads.append(statement)
                    time.sleep(2.2)

            event.listen(reading, "before_cursor_execute", slow_read)
            try:
                answer = browser.send("GET", "/session")
            finally:
                event.remove(reading, "before_cursor_execute", slow_read)
            assert reads and (answer.status, answer.error["code"], answer.result) == (401, "sign_in_needed", None)
            assert PRE_SESSION in browser.cookies and login(browser).status == 200  # The page can sign in with it.

            # Signing in again replaces a live session and keeps its last moment. A dead one gives 12 new hours.
            fresh()
            browser = signed_in()
            force("UPDATE identity.session SET expires_at = expires_at - interval '11 hours'")
            before = dict(browser.cookies)
            signed_in(browser=browser)
            assert live() == 1 and count("identity.session", "prior_id IS NOT NULL") == 1
            assert sql("SELECT count(DISTINCT expires_at) FROM identity.session").stdout.strip() == "1"
            after, browser.cookies = browser.cookies, before
            assert browser.send("GET", "/session").status == 401
            browser.cookies = after
            last_used("31 minutes")
            signed_in(browser=browser)
            assert live() == 1 and count("identity.session", "prior_id IS NULL AND revoked_at IS NULL "
                                                             "AND expires_at > now() + interval '11 hours'") == 1
            signed_in(guest, browser)  # Another person on the same page ends the first session and starts anew.
            assert live() == 1 and count("identity.session", "revoked_at IS NULL AND prior_id IS NULL") == 1

            # One code sent twice at the same moment opens one session.
            fresh()
            twins = [page(), page()]
            assert [login(one).status for one in twins] == [200, 200]
            proof, together = code(owner), Barrier(2)

            def at_once(one):
                together.wait(20)
                return verify(one, proof).status

            assert sorted(pool.map(at_once, twins)) == [200, 401] and live() == 1

            # A session answers 60 requests a minute. The next one waits, and another session does not.
            fresh()
            busy, calm = signed_in(), signed_in(guest)
            monkeypatch.setattr(sign_in, "time", SimpleNamespace(time=time.time, monotonic=lambda: 600.0))
            monkeypatch.setattr(sign_in, "REQUESTS_A_MINUTE", 3)
            answers = [busy.send("GET", "/session") for _ in range(4)]
            assert [one.status for one in answers] == [200, 200, 200, 429]
            assert answers[-1].headers["Retry-After"] == "60"
            assert calm.send("GET", "/session").status == 200
            # A stop still works then, but only for this session and its own page.
            assert change(busy, False, '"1"')[0] == 429 and change(busy, True) == (200, True)
            token, busy.token = busy.token, calm.token
            assert change(busy, True) == (403, "page_expired")
            busy.token = token
            force("UPDATE identity.session SET revoked_at = now()")
            assert change(busy, True) == (401, "sign_in_needed")
            monkeypatch.setattr(sign_in, "time", time)
            monkeypatch.setattr(sign_in, "REQUESTS_A_MINUTE", 60)

            # A clock that disagrees or was set back stops sign-in before a try is counted.
            fresh()
            browser = page()
            assert identity_store.clock_is_sound(engine)
            for wrong in (-10, 10):
                assert not identity_store.clock_is_sound(engine, lambda: time.time() + wrong)
            force("UPDATE identity.factor SET last_step = extract(epoch FROM now()) / 30 + 3 WHERE kind = 'totp'")
            answer = login(browser)
            assert (answer.status, answer.error["code"], failures()) == (503, "clock_wrong", 0)
            assert not identity_store.clock_is_sound(engine)

            # A fault inside the program shows and logs no private value.
            fresh()
            caplog.clear()
            with monkeypatch.context() as broken:
                broken.setattr(credentials, "verify_password", lambda stored, typed: int(typed))
                answer = login(browser)
            assert (answer.status, answer.error["code"]) == (500, "failed") and owner.password not in answer.text
            assert "ValueError at app/sign_in.py:" in caplog.text
            with monkeypatch.context() as broken:
                broken.setenv("PIP_PHASE1_SIGN_IN_PASSWORD", "wrong")
                working, app.state.sign_in_engine = app.state.sign_in_engine, create_database_engine(SIGN_IN_ROLE)
                answer, health = login(browser), browser.send("GET", "/health")
                app.state.sign_in_engine = working
            assert (answer.status, answer.error["code"], answer.error["retryable"]) == (503, "unavailable", True)
            # The app is not ready when only one of its two logins works.
            assert (health.status, health.text) == (503, '{"status":"unavailable"}')
            assert browser.send("GET", "/health").status == 200
            fresh()
            assert login(browser).status == 200

        # The database keeps its own rules for the sign-in login. Each refused call leaves nothing behind.
        def ready(person=owner, seconds=None):
            """Count a try and open a challenge, as the program does after a good password."""
            force("UPDATE identity.factor SET last_step = 0 WHERE kind = 'totp'")
            tokens = SimpleNamespace(challenge=secrets.token_bytes(32), page=secrets.token_bytes(32))
            account = identity_store.call_row(engine, "sign_in_account", person.login)
            call(engine, "open_challenge", account.account_id, account.generation, new_try(), tokens.challenge,
                 tokens.page)
            if seconds:
                force(f"UPDATE identity.challenge SET expires_at = clock_timestamp() + interval '{seconds} seconds' "
                      "WHERE consumed_at IS NULL")
            return tokens

        def new_try():
            return call(engine, "reserve_attempt", secrets.token_bytes(32), secrets.token_bytes(32))

        def finish(tokens, on=None, earlier=None, **changes):
            values = {"challenge": tokens.challenge, "page": tokens.page, "try": new_try(),
                      "reference": owner.reference, "step": changes["step"] if "step" in changes else step_now(),
                      "session": secrets.token_bytes(32), "earlier": earlier, "request": uuid4(), **changes}
            try:
                if on is None:
                    call(engine, "finish_sign_in", *values.values())
                else:
                    marks = ", ".join(["%s"] * len(values))
                    on.exec_driver_sql(f"SELECT identity.finish_sign_in({marks})", tuple(values.values()))
            except DBAPIError as error:
                return error.orig.sqlstate
            return values["session"]

        fresh()
        tokens = ready()
        for changes in ({"try": uuid4()}, {"try": None}, {"page": b"x"}, {"challenge": b"x"},
                        {"reference": guest.reference}, {"step": step_now() - 2}, {"step": None}):
            assert finish(tokens, **changes) == "28000", changes
        assert finish(tokens, step=step_now() + 1) == "28000"
        assert finish(tokens, session=None) == "23502"
        force(f"INSERT INTO identity.membership (id, owner_id, workspace_id, principal_id, role, state) SELECT "
              f"gen_random_uuid(), owner_id, '{guest_home}', owner_id, 'owner', 'active' FROM identity.workspace "
              f"WHERE id = '{home}'")
        assert finish(tokens) == "28000"  # Two memberships leave open which records the session is for.
        force(f"DELETE FROM identity.membership WHERE workspace_id = '{guest_home}' AND owner_id <> '{guest_id}'")
        assert live() == 0 and count("identity.challenge", "consumed_at IS NULL") == 1
        account = identity_store.call_row(engine, "sign_in_account", owner.login)
        for generation, counted in ((2, new_try()), (1, uuid4())):
            with pytest.raises(DBAPIError, match="Sign-in was refused"):
                call(engine, "open_challenge", account.account_id, generation, counted, b"c", b"p")
        older = engine.execution_options(isolation_level="REPEATABLE READ")
        for routine, *values in (("open_challenge", uuid4(), 1, uuid4(), b"c", b"p"), ("count_code_try", b"c", b"p"),
                                 ("finish_sign_in", b"c", b"p", uuid4(), uuid4(), 1, b"s", None, uuid4()),
                                 ("end_session", b"s", uuid4())):
            with pytest.raises(DBAPIError, match="Use a read committed transaction"):
                call(older, routine, *values)

        # A challenge that ends while the last step waits opens no session.
        waiting = "wait_event_type = 'Lock' AND usename = 'pip_sign_in'"
        step = step_now()  # Working out a step can take seconds, so it comes before any limit or wait.
        with held(client, admin_env, sql, f"SELECT FROM identity.workspace WHERE id = '{home}' FOR UPDATE"):
            late = pool.submit(finish, ready(seconds=6), step=step)
            wait_for(sql, waiting)
            time.sleep(6)
        assert late.result(20) == "28000" and live() == 0

        # Logout and a new sign-in in the same session at the same moment. Logout also ends the one that replaced it.
        fresh()
        first = finish(ready())
        tokens = ready()
        with engine.connect() as rotation:
            second = finish(tokens, on=rotation, earlier=first)
            ending = pool.submit(call, engine, "end_session", first, uuid4())
            wait_for(sql, waiting)
            rotation.commit()
        ending.result(20)
        assert count("identity.session", "prior_id IS NOT NULL") == 1 and live() == 0
        # The other way round the logout is complete first, so the new sign-in stands alone.
        first, tokens, step = finish(ready()), ready(), step_now()
        with engine.connect() as ending:
            ending.exec_driver_sql("SELECT identity.end_session(%s, %s)", (first, uuid4()))
            starting = pool.submit(finish, tokens, earlier=first, step=step)
            wait_for(sql, waiting)
            ending.commit()
        assert len(starting.result(20)) == 32 and live() == 1
        assert count("identity.session", "prior_id IS NULL AND revoked_at IS NULL") == 1
        # A request that is using the session does not make the next request wait.
        last_used("2 minutes")
        with app_connection(api_env) as using:
            using.exec_driver_sql("SELECT identity.bind_session(%s)", (starting.result(),))
            pool.submit(call, engine, "touch_session", starting.result()).result(3)

        # Neither log holds a private value, and the refusals above did reach the server log.
        sent.extend(one for value in (first, second, starting.result()) for one in (value.hex(),))
        log = (tmp_path / "postgres.log").read_text(encoding="utf-8", errors="replace") + caplog.text
        assert "Sign-in was refused" in log
        private = {"gmail", "$argon2id$", *(value for value in sent if len(value) > 6)}
        assert [value for value in private if value.lower() in log.lower()] == []
    finally:
        pool.shutdown()
        setup_engine.dispose()
        engine.dispose()
        for name in saved:
            secret_store.remove(name)


@contextmanager
def app_connection(api_env):
    """Open a transaction as the API's data login."""
    engine = create_database_engine()
    try:
        with engine.begin() as connection:
            yield connection
    finally:
        engine.dispose()
