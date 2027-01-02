"""Replace a lost authenticator, and disable an account, with made-up people and a disposable database."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
import re
import secrets
import sys
from threading import Timer
import time
from types import SimpleNamespace
from uuid import uuid4

from argon2 import PasswordHasher
import pytest
from sqlalchemy.exc import DBAPIError

from app import credentials, secret_store, setup
from app.database import API_ROLE, SETUP_ROLE, SIGN_IN_ROLE, create_database_engine
from app.identity_store import call, call_row
from test_phase1_startup import DB_PORT, PATCHED_BIN, cluster, held, run, wait_for


@pytest.mark.parametrize("cluster", [PATCHED_BIN], indirect=True)
def test_recovery_and_account_state(cluster, monkeypatch, tmp_path, capsys):
    _, api_env, migration_env, client, admin_env = cluster
    run(sys.executable, "-m", "alembic", "upgrade", "head", env=migration_env)

    def sql(statement, *, check=True):
        return run(*client, "-v", "VERBOSITY=verbose", "-c", statement, env=admin_env, check=check)

    def value(statement):
        return sql(f"SELECT {statement}").stdout.strip()

    setup_password = secrets.token_hex(32)
    run(*client, input_text=f"ALTER ROLE pip_setup PASSWORD '{setup_password}'", env=admin_env)
    monkeypatch.setenv("PIP_PHASE1_SETUP_PASSWORD", setup_password)
    monkeypatch.setenv("PIP_PHASE1_DB_PORT", str(DB_PORT))
    for name in ("PIP_PHASE1_DB_PASSWORD", "PIP_PHASE1_SIGN_IN_PASSWORD"):
        monkeypatch.setenv(name, api_env[name])
    # The real cost is checked in the credential tests. This one keeps the run short.
    quick = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)
    monkeypatch.setattr(credentials, "_hasher", quick)
    monkeypatch.setattr(credentials, "_DECOY", quick.hash("nobody"))
    monkeypatch.setattr(credentials, "_APPROVED", re.compile("[$]argon2id[$]v=19[$]m=8,t=1,p=1[$].+"))

    monkeypatch.setattr(secret_store, "PREFIX", f"PIP test {secrets.token_hex(4)}")
    saved, shown_secrets = set(), []
    save, address = secret_store.save, credentials.authenticator_address
    monkeypatch.setattr(secret_store, "save", lambda name, secret: (saved.add(name), save(name, secret)))

    def record_address(login, secret):
        shown_secrets.append(secret)
        return address(login, secret)

    monkeypatch.setattr(credentials, "authenticator_address", record_address)

    def kept_secrets():
        kept = set()
        for name in saved:
            try:
                kept.add((name, secret_store.load(name)))
            except LookupError:
                pass
        return {secret for name, secret in kept if name.startswith("authenticator/")}

    def step_now():
        """Return the current step with at least 5 seconds of it left."""
        if time.time() % 30 > 25:
            time.sleep(30.2 - time.time() % 30)
        return int(time.time()) // 30

    def code(secret=None):
        return credentials._authenticator_code(secret or shown_secrets[-1], step_now())

    def command(*arguments, answers=(), hidden=()):
        """Run the command as the person types it. Return its exit code and what it printed."""
        answers, hidden = iter(answers), iter(hidden)

        def answer(source):
            given = next(source)
            return given() if callable(given) else given

        with monkeypatch.context() as typed:
            typed.setattr(sys, "argv", ["app.setup", *arguments])
            typed.setattr(sys.stdin, "isatty", lambda: True)
            typed.setattr(sys.stdout, "isatty", lambda: True)
            typed.setattr(setup, "just_fix_windows_console", lambda: None)
            typed.setattr("builtins.input", lambda _: answer(answers))
            typed.setattr(setup, "getpass", lambda _: answer(hidden))
            capsys.readouterr()
            result = setup.main()
        assert next(answers, None) is None and next(hidden, None) is None
        return result, *capsys.readouterr()

    setup_engine, sign_in_engine = create_database_engine(SETUP_ROLE), create_database_engine(SIGN_IN_ROLE)
    api_engine = create_database_engine(API_ROLE)
    pool = ThreadPoolExecutor(4)
    login, password = "ownerone@gmail.com", "a made-up phrase for tests"
    owner = SimpleNamespace(secret=secrets.token_bytes(20), reference=uuid4())

    service_grant = uuid4()

    def new_try():
        return call(setup_engine, "reserve_attempt", secrets.token_bytes(32), secrets.token_bytes(32))

    def refused(run_call, *values, **named):
        """Return how the database refused the call, or None."""
        try:
            run_call(*values, **named)
        except DBAPIError as error:
            return error.orig.sqlstate

    def begin_sign_in():
        """Prove the password as the web program does. Return the values of the second step."""
        account = call_row(sign_in_engine, "sign_in_account", login)
        challenge = secrets.token_bytes(32)
        call(sign_in_engine, "open_challenge", account.account_id, account.generation, new_try(), challenge, b"page")
        return challenge

    def finish_values(challenge, reference=None, earlier=None):
        return (challenge, b"page", new_try(), reference or owner.reference, step_now(), secrets.token_bytes(32),
                earlier, uuid4())

    def forget_steps():
        """Let one code open several sessions, so the test need not wait for the next one."""
        sql("SET session_replication_role = replica; UPDATE identity.factor SET last_step = 0 WHERE kind = 'totp'")

    def sign_in(reference=None, earlier=None):
        forget_steps()
        values = finish_values(begin_sign_in(), reference, earlier)
        call(sign_in_engine, "finish_sign_in", *values)
        return values[5]

    def session_works(token):
        return refused(call, api_engine, "bind_session", token) is None

    def new_job(service=False):
        """Add a running job at the current authority, with its own lease proof. A service job names no person."""
        number, proof = uuid4(), secrets.token_hex(16)
        sql(f"""
            INSERT INTO runtime.job (id, owner_id, workspace_id, kind, occurrence_key, period_key, principal_id,
                grant_id, authority_generation, privacy_generation, input_revision, input, due_at)
            SELECT '{number}', c.owner_id, c.workspace_id, 'test', '{number}', '1',
                {f"NULL, '{service_grant}'" if service else "c.owner_id, NULL"},
                authority_generation, privacy_generation, 1, '{{}}', now() FROM policy.control AS c
            WHERE owner_id = (SELECT id FROM identity.account WHERE login = '{login}')
        """)
        sql(f"UPDATE runtime.job SET state = 'running', attempts = 1, lease_token = 1, lease_proof_hash = "
            f"sha256('{proof}'), lease_expires_at = now() + interval '1 hour' WHERE id = '{number}'")
        return number, proof

    def job_works(job):
        tried = sql(f"SET SESSION AUTHORIZATION pip_worker; SELECT identity.bind_job('{job[0]}', '{job[1]}')",
                    check=False)
        assert tried.returncode == 0 or "28000" in tried.stderr, tried.stderr
        return tried.returncode == 0

    def generations():
        return value("credential_generation || ' ' || authority_generation FROM identity.account AS a "
                     f"JOIN policy.control AS c ON c.owner_id = a.id WHERE login = '{login}'")

    def failures():
        return int(value("count(*) FROM identity.auth_failure"))

    def everything():
        """Return every row that a refused call must leave as it was."""
        return sql("; ".join(f"SELECT * FROM {table} ORDER BY 1" for table in (
            "identity.account", "identity.factor", "identity.session", "identity.challenge", "policy.control",
            "runtime.audit_event"))).stdout

    try:
        codes = credentials.new_recovery_codes()
        secret_store.save(f"authenticator/{owner.reference}", owner.secret)
        call(setup_engine, "start_journal", uuid4())
        call(setup_engine, "create_first_owner", setup._proof(setup.new_setup_secret(setup_engine)), login,
             quick.hash(password), owner.reference, step_now(),
             [quick.hash(credentials.plain_recovery_code(one)) for one in codes],
             datetime.now(UTC) + timedelta(minutes=1))
        # A second person has an own workspace. Nothing below may touch it.
        other = uuid4()
        run(*client, env=admin_env, input_text=f"""
            INSERT INTO identity.account (id, login, password_hash, state)
                VALUES ('{other}', 'guest@gmail.com', '{quick.hash("another made-up phrase")}', 'active');
            INSERT INTO identity.workspace (id, owner_id, name, state) VALUES ('{other}', '{other}', 'Guest', 'active');
            INSERT INTO identity.membership (id, owner_id, workspace_id, principal_id, role, state)
                VALUES ('{other}', '{other}', '{other}', '{other}', 'owner', 'active');
            INSERT INTO policy.control (id, owner_id, workspace_id) VALUES ('{other}', '{other}', '{other}');
            INSERT INTO identity.factor (id, account_id, kind, recovery_hash)
                VALUES ('{other}', '{other}', 'recovery_code', '{quick.hash("BBBBBBBBBBBBBBB")}');
            INSERT INTO identity.session (id, account_id, membership_id, token_hash, auth_level, generation,
                    password_verified_at, code_verified_at, seen_at, expires_at)
                VALUES ('{other}', '{other}', '{other}', sha256('guest'), 2, 1, now(), now(), now(),
                    now() + interval '1 hour');
            UPDATE policy.control SET stopped = false;
            INSERT INTO policy."grant" (id, owner_id, workspace_id, service_key, purpose, target_kind, target_ref,
                    valid_from)
                SELECT '{service_grant}', owner_id, workspace_id, 'job_runner', 'test', 'identity.workspace',
                    workspace_id, now() FROM policy.control WHERE owner_id <> '{other}';
        """)

        # Every wrong proof gets the same answer, counts once and changes nothing. The sixth is not read.
        session, job, service_job = sign_in(), new_job(), new_job(service=True)
        assert session_works(session) and job_works(job) and job_works(service_job)
        before = everything()
        wrong = (1, "These details are not right.\n")
        for person, typed in (
            ("nobody@gmail.com", (password, codes[0])), ("Owner.One@gmail.com", ("a wrong made-up phrase", codes[0])),
            (login, (password, "BBBBB-BBBBB-BBBBB")), (login, (password, "")), (login, (codes[0], password)),
        ):
            assert command("recover", answers=[person], hidden=typed)[::2] == wrong
        assert failures() == 5 and everything() == before
        assert command("recover", answers=[login])[::2] == (
            1, "Too many wrong tries. Wait 15 minutes, then start again.\n")
        sql("TRUNCATE identity.auth_failure")
        assert command("recover", answers=["owner+one@gmail.com"])[0] == 1
        assert command("recover", "now")[0] == 1 and failures() == 0 and everything() == before

        # The time ends while the QR is open. The earlier authenticator, session and codes still work.
        real_call, ends = setup._call, []

        def open_for(seconds):
            """Let the stored recovery end after this time. Opening it is slow, which must not add a second deadline."""
            def call(engine, routine, *values):
                if routine != "open_recovery":
                    return real_call(engine, routine, *values)
                time.sleep(2)
                stored = "SELECT expires_at FROM identity.challenge WHERE purpose = 'enrol'"
                assert real_call(engine, routine, *values) == datetime.fromisoformat(sql(stored).stdout.strip())
                sql("SET session_replication_role = replica; UPDATE identity.challenge "
                    f"SET expires_at = clock_timestamp() + interval '{seconds} seconds'")
                ends.append(datetime.fromisoformat(sql(stored).stdout.strip()))
                return ends[-1]
            return call

        with monkeypatch.context() as short:
            short.setattr(setup, "_call", open_for(0))
            assert command("recover", answers=[login, code], hidden=[password, codes[0]])[::2] == (
                1, "The time is over and nothing has changed. Start again with the same codes.\n")
        assert failures() == 0 and session_works(session) and kept_secrets() == {owner.secret}
        # The end on the screen is the stored one. A right code before it is refused if the last step waits past it.
        with held(client, admin_env, sql, "SELECT FROM identity.workspace FOR UPDATE") as holder:
            def code_then_wait():
                proof = code()
                Timer((ends[-1] - datetime.now(UTC)).total_seconds() + 0.5, holder.stdin.close).start()
                return proof

            with monkeypatch.context() as short:
                short.setattr(setup, "_call", open_for(10))
                result, printed, errors = command(
                    "recover", answers=[login, code_then_wait], hidden=[password, codes[0]])
        assert (result, errors) == (1, "The database stopped setup: Recovery was refused. Start again.\n")
        assert f"It works until {ends[-1].astimezone():%H:%M:%S}." in printed
        assert session_works(session) and kept_secrets() == {owner.secret} and generations() == "1 1"
        sql("TRUNCATE identity.auth_failure")
        # A database that stops answering at the end leaves the earlier authenticator in use.

        def lose(before_error, engine, routine, *values):
            if routine == "finish_recovery":
                before_error(engine, routine, *values)
                raise DBAPIError("made-up", None, ConnectionError("made-up"))
            return real_call(engine, routine, *values)

        with monkeypatch.context() as broken:
            broken.setattr(setup, "_call", lambda *values: lose(lambda *_: None, *values))
            assert command("recover", answers=[login, code], hidden=[password, codes[0]])[0] == 1
        assert kept_secrets() == {owner.secret} and session_works(session) and generations() == "1 1"

        # The whole flow. Only a code from the last QR works, and until then the earlier authenticator does.
        waiting_challenge = begin_sign_in()
        shown_secrets.clear()

        def first_qr_code():
            assert session_works(sign_in(earlier=session)) and kept_secrets() == {owner.secret}
            return code(shown_secrets[0])

        result, printed, errors = command(
            "recover", answers=[login, "n", first_qr_code, code, ""], hidden=[password, codes[3].lower()])
        assert (result, errors, len(shown_secrets)) == (0, "", 2)
        new_codes = re.findall(r"^(?:[2-9A-Z]{5}-){2}[2-9A-Z]{5}$", printed, re.MULTILINE)
        assert len(set(new_codes)) == 10 and not set(new_codes) & set(codes)
        assert printed.count("That code is not right") == 1 and password not in printed
        assert generations() == "2 2" and kept_secrets() == {shown_secrets[-1]}
        assert value("max(personal_generation) FROM policy.control") == "2"
        assert value("count(*) FROM identity.session WHERE revoked_at IS NULL") == "1"  # The guest's.
        assert value("count(*) FROM identity.challenge") == "0" and not session_works(session)
        assert not job_works(job) and job_works(new_job())
        assert not job_works(service_job) and job_works(new_job(service=True))
        assert value("string_agg(DISTINCT revision::text, ' ') FROM policy.control WHERE owner_id = "
                     f"'{other}'") == "1" and session_works(b"guest")
        factors = value("string_agg(n::text, ' ' ORDER BY kind, live, used) FROM (SELECT kind, "
                        "revoked_at IS NULL AS live, used_at IS NOT NULL AS used, count(*) AS n "
                        f"FROM identity.factor WHERE account_id <> '{other}' GROUP BY 1, 2, 3) AS f")
        assert factors == "9 1 10 1 1"
        events = "string_agg(actor_kind || ' ' || use_case, ', ' ORDER BY occurred_at) FROM runtime.audit_event " \
                 "WHERE use_case NOT LIKE '%sign%' AND use_case <> 'identity.first_owner'"
        assert value(events) == "account identity.recovery"
        earlier_reference = owner.reference
        owner.secret = shown_secrets[-1]
        owner.reference = value("secret_ref FROM identity.factor WHERE kind = 'totp' AND revoked_at IS NULL")
        assert refused(call, sign_in_engine, "finish_sign_in", *finish_values(waiting_challenge)) == "28000"
        assert refused(sign_in, earlier_reference) == "28000" and session_works(sign_in())
        sql("TRUNCATE identity.auth_failure")
        for old in codes[:4]:
            assert command("recover", answers=[login], hidden=[password, old])[::2] == wrong
        sql("TRUNCATE identity.auth_failure")
        codes = new_codes

        # The database stops answering after the commit. The new codes are shown, because the earlier ones are gone.
        def silent(engine, routine, *values):
            if routine == "secret_is_linked":
                raise DBAPIError("made-up", None, ConnectionError("made-up"))
            return lose(real_call, engine, routine, *values)

        with monkeypatch.context() as broken:
            broken.setattr(setup, "_call", silent)
            result, printed, errors = command("recover", answers=[login, code, ""], hidden=[password, codes[9]])
        assert (result, errors) == (1, "The result is unknown. Try to sign in when the database is back.\n")
        codes = re.findall(r"^(?:[2-9A-Z]{5}-){2}[2-9A-Z]{5}$", printed, re.MULTILINE)
        assert setup.UNKNOWN in printed and len(codes) == 10 and generations() == "3 3"
        assert kept_secrets() == {owner.secret, shown_secrets[-1]}  # The program could not know which one to remove.
        secret_store.remove(f"authenticator/{owner.reference}")

        # The connection is lost after the change was saved. The new codes still reach the screen.
        with monkeypatch.context() as broken:
            broken.setattr(setup, "_call", lambda *values: lose(real_call, *values))
            result, printed, _ = command("recover", answers=[login, code, ""], hidden=[password, codes[0]])
        codes = re.findall(r"^(?:[2-9A-Z]{5}-){2}[2-9A-Z]{5}$", printed, re.MULTILINE)
        assert result == 0 and len(codes) == 10 and kept_secrets() == {shown_secrets[-1]} and generations() == "4 4"
        owner.secret = shown_secrets[-1]
        owner.reference = value("secret_ref FROM identity.factor WHERE kind = 'totp' AND revoked_at IS NULL")

        # The routines keep their own rules for any caller of the setup login. A refusal leaves nothing behind.
        hashes = [quick.hash(one) for one in "0123456789"]

        def open_recovery(**changes):
            account = call_row(setup_engine, "recovery_account", login)
            values = {"person": account.account_id, "generation": account.generation, "try": new_try(),
                      "challenge": secrets.token_bytes(32), **changes}
            call(setup_engine, "open_recovery", *values.values())
            return values["challenge"]

        def finish_recovery(challenge, on=None, **changes):
            values = {"challenge": challenge, "used": call_row(setup_engine, "recovery_account", login).code_ids[0],
                      "try": new_try(), "reference": uuid4(), "step": None, "recovery": hashes, **changes}
            if "step" not in changes:
                values["step"] = step_now()
            if on is None:
                return call(setup_engine, "finish_recovery", *values.values())
            on.exec_driver_sql("SELECT identity.finish_recovery(%s, %s, %s, %s, %s, %s)", tuple(values.values()))

        before = everything()
        for changes in ({"generation": 3}, {"person": other, "generation": 2}, {"try": uuid4()}, {"try": None}):
            assert refused(open_recovery, **changes) == "28000", changes
        assert everything() == before
        replaced, challenge = open_recovery(), open_recovery()
        before = everything()
        used_code = value("id FROM identity.factor WHERE used_at IS NOT NULL LIMIT 1")
        for changes, state in (
            ({"used": other}, "28000"), ({"used": used_code}, "28000"), ({"used": None}, "28000"),
            ({"try": uuid4()}, "28000"), ({"try": None}, "28000"), ({"step": None}, "23514"),
            ({"reference": None}, "23514"), ({"recovery": hashes[:9]}, "23514"),
            ({"recovery": [*hashes[:9], hashes[0]]}, "23514"), ({"recovery": None}, "23514"),
        ):
            assert refused(finish_recovery, challenge, **changes) == state, changes
        for steps in (-2, 1):
            assert refused(finish_recovery, challenge, step=step_now() + steps) == "28000"
        sign_in_challenge = begin_sign_in()
        for unknown in (replaced, b"x", None, sign_in_challenge):
            assert refused(finish_recovery, unknown) == "28000"
        sql("DELETE FROM identity.challenge WHERE purpose = 'sign_in'")
        assert everything() == before
        older = setup_engine.execution_options(isolation_level="REPEATABLE READ")
        for routine, *values in (("open_recovery", uuid4(), 1, uuid4(), b"c"), ("set_account_state", login, "active"),
                                 ("finish_recovery", b"c", uuid4(), uuid4(), uuid4(), 1, hashes)):
            with pytest.raises(DBAPIError, match="Use a read committed transaction"):
                call(older, routine, *values)
        with pytest.raises(DBAPIError, match="permission denied"):
            call(setup_engine, "end_authority", uuid4(), "operator", "identity.test", True)

        # The time ends while the last step waits. Nothing has changed.
        waiting = "wait_event_type = 'Lock' AND usename = '{}'".format
        step = step_now()  # Working out a step can take seconds, so it comes before any limit or wait.
        with held(client, admin_env, sql, "SELECT FROM identity.workspace FOR UPDATE"):
            sql("SET session_replication_role = replica; UPDATE identity.challenge "
                "SET expires_at = clock_timestamp() + interval '6 seconds'")
            before = everything()
            late = pool.submit(refused, finish_recovery, challenge, step=step)
            wait_for(sql, waiting("pip_setup"))
            time.sleep(6)
        assert late.result(20) == "28000" and everything() == before

        # A disabled account has no session, no sign-in, no recovery and no job. Setup stays closed.
        session, job, service_job, challenge = sign_in(), new_job(), new_job(service=True), open_recovery()
        before = everything()
        assert command("disable", answers=[login, "no"])[::2] == (1, "Nothing has changed.\n")
        assert command("disable", answers=["nobody@gmail.com", "yes"])[::2] == (
            1, "This account is already disabled, or it does not exist.\n")
        assert everything() == before
        assert command("disable", answers=["Owner.One@gmail.com", "yes"]) == (0, "The account is disabled.\n", "")
        assert not session_works(session) and generations() == "5 5"
        assert value("string_agg(kill_generation::text, ' ' ORDER BY stopped) FROM policy.control") == "1 2"
        made_while_disabled = new_job(), new_job(service=True)
        assert not any(job_works(one) for one in (job, service_job, *made_while_disabled))
        assert call_row(sign_in_engine, "sign_in_account", login) is None
        assert call_row(setup_engine, "recovery_account", login) is None
        assert value("count(*) FROM identity.challenge") == "0" and session_works(b"guest")
        assert command("recover", answers=[login], hidden=[password, codes[0]])[::2] == wrong
        assert command("disable", answers=[login, "yes"])[0] == 1 and generations() == "5 5"
        assert command()[::2] == (1, setup.CLOSED + "\n")

        # Enabling it brings back sign-in with the same proofs and keeps the stop. When the owner ends the stop,
        # earlier sessions and jobs still stay ended.
        assert command("enable", answers=[login, "yes"]) == (0, "The account is active.\n", "")
        assert generations() == "6 6" and session_works(sign_in()) and not job_works(new_job(service=True))
        assert value("string_agg(stopped::text, ' ' ORDER BY stopped) FROM policy.control") == "false true"
        sql("UPDATE policy.control SET stopped = false")
        assert not session_works(session) and refused(open_recovery, generation=5) == "28000"
        assert not any(job_works(one) for one in (job, service_job, *made_while_disabled))
        assert job_works(new_job()) and job_works(new_job(service=True))
        assert value(events) == ("account identity.recovery, account identity.recovery, account identity.recovery, "
                                 "operator identity.account_disabled, operator identity.account_active")
        assert value(f"count(*) FROM runtime.audit_event WHERE owner_id = '{other}'") == "0"

        # Sign-in and disable at the same moment. Whichever comes first, no session is left.
        def disable_on(connection):
            connection.exec_driver_sql("SELECT identity.set_account_state(%s, %s)", (login, "disabled"))

        live = f"count(*) FROM identity.session WHERE revoked_at IS NULL AND account_id <> '{other}'"
        session = sign_in()
        forget_steps()
        values = finish_values(begin_sign_in(), earlier=session)
        with sign_in_engine.connect() as rotation:
            rotation.exec_driver_sql(
                f"SELECT identity.finish_sign_in({', '.join(['%s'] * len(values))})", values)
            disabling = pool.submit(call, setup_engine, "set_account_state", login, "disabled")
            wait_for(sql, waiting("pip_setup"))
            rotation.commit()
        assert disabling.result(20) is True and value(live) == "0" and not session_works(values[5])
        call(setup_engine, "set_account_state", login, "active")
        forget_steps()
        values = finish_values(begin_sign_in())
        with setup_engine.connect() as disabling:
            disable_on(disabling)
            starting = pool.submit(refused, call, sign_in_engine, "finish_sign_in", *values)
            wait_for(sql, waiting("pip_sign_in"))
            disabling.commit()
        assert starting.result(20) == "28000" and value(live) == "0"
        call(setup_engine, "set_account_state", login, "active")
        # A request that already has its scope finishes first. The next one is refused.
        session = sign_in()
        with api_engine.connect() as using:
            using.exec_driver_sql("SELECT identity.bind_session(%s)", (session,))
            disabling = pool.submit(call, setup_engine, "set_account_state", login, "disabled")
            wait_for(sql, waiting("pip_setup"))
            using.commit()
        assert disabling.result(20) is True and not session_works(session)
        call(setup_engine, "set_account_state", login, "active")
        # Two people recover with the same code at the same moment. The later one is refused.
        challenge, step = open_recovery(), step_now()
        with setup_engine.connect() as first:
            finish_recovery(challenge, on=first, step=step)
            second = pool.submit(refused, finish_recovery, challenge, step=step)
            wait_for(sql, waiting("pip_setup"))
            first.commit()
        assert second.result(20) == "28000"

        log = (tmp_path / "postgres.log").read_text(encoding="utf-8", errors="replace").lower()
        assert "recovery was refused" in log
        private = (login, "gmail", "argon2id", password, *codes, *(secret.hex() for secret in shown_secrets))
        assert [one for one in private if one.lower() in log] == []
    finally:
        pool.shutdown()
        for engine in (setup_engine, sign_in_engine, api_engine):
            engine.dispose()
        for name in saved:
            secret_store.remove(name)
