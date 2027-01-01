"""Claim, run and recover made-up jobs of two owners in a disposable database."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
from pathlib import Path
import subprocess
import sys
from threading import Event
import time
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import event

from app import error_log, local_sink, runner
from app.database import ROOT, SIGN_IN_ROLE, WORKER_ROLE, create_database_engine
from app.identity_store import call_row
from test_phase1_startup import DB_PORT, PATCHED_BIN, cluster, held, insert, run, uid, wait_for


OWNER, GUEST, HOME, GUEST_HOME, GRANT = (uid(number) for number in range(1, 6))
ENCODED = "'$argon2id$v=19$m=65536,t=3,p=4$" + "A" * 22 + "$" + "A" * 43 + "'"


@contextmanager
def made_up_jobs(cluster, monkeypatch):
    """Prepare two owners in an empty database, and give a test the means to add, watch and disturb jobs."""
    _, api_env, migration_env, client, admin_env = cluster
    run(sys.executable, "-m", "alembic", "upgrade", "head", env=migration_env)

    def sql(statement):
        return run(*client, "-c", statement, env=admin_env)

    def value(statement):
        return sql(statement).stdout.strip()

    def force(statement):
        """Change what no login may change, such as the clock of a lease."""
        sql(f"SET session_replication_role = replica; {statement}")

    script = []
    for number, (person, home) in enumerate(((OWNER, HOME), (GUEST, GUEST_HOME)), 1):
        script += [
            insert("identity.account", id=person, login=f"'made.up{number}@gmail.com'", password_hash=ENCODED,
                   state="'active'"),
            insert("identity.workspace", id=home, owner_id=person, name="'Home'", state="'active'"),
            insert("identity.membership", id=uid(20 + number), owner_id=person, workspace_id=home,
                   principal_id=person, role="'owner'", state="'active'"),
            insert("policy.control", id=uid(30 + number), owner_id=person, workspace_id=home, stopped="false"),
            insert("ingest.source", id=uid(40 + number), owner_id=person, workspace_id=home, provider="'made_up'",
                   purpose="'daily_prices'", rights_state="'confirmed'"),
            insert("ingest.batch", id=uid(50 + number), owner_id=person, workspace_id=home, source_id=uid(40 + number),
                   rights_revision=1, input_hash="sha256('x')", actor_id=person, domain="'market'",
                   schema_version="'eod-v1'", parser_version="'x'"),
        ]
    script.append(insert('policy."grant"', id=GRANT, owner_id=OWNER, workspace_id=HOME, service_key="'job_runner'",
                         purpose="'import_summary'", target_kind="'identity.workspace'", target_ref=HOME,
                         valid_from="now()"))
    sql(";".join(script))
    numbers = iter(range(1000, 9000))

    def add_job(person=OWNER, home=HOME, receipt=0, **values):
        """Queue a job with a receipt of this count, or without one."""
        number = next(numbers)
        now = f"(SELECT {{}} FROM policy.control WHERE workspace_id = {home})"
        script = [insert("runtime.job", **{
            "id": uid(number), "owner_id": person, "workspace_id": home, "kind": "'import_summary'",
            "occurrence_key": f"'{number}/1'", "period_key": "'x'", "principal_id": person,
            "authority_generation": now.format("authority_generation"),
            "privacy_generation": now.format("privacy_generation"), "input_revision": 1,
            "input": "'{}'" if receipt is None else f"jsonb_build_object('receipt_id', {uid(number)})",
            "due_at": "now()", **values})]
        if receipt is not None:
            script.append(insert("ingest.receipt", id=uid(number), owner_id=person, workspace_id=home,
                       batch_id=uid(51 if person == OWNER else 52), preview_revision=number,
                       selection_hash="sha256('x')", committed_count=receipt, job_id=uid(number)))
        sql(";".join(script))
        return uid(number)

    def job(number):
        """Return the state, the tries, the result and the outcome of each attempt."""
        return json.loads(value(f"""
            SELECT jsonb_build_array(state, attempts, result,
                (SELECT COALESCE(jsonb_agg(outcome ORDER BY lease_token), '[]')
                FROM runtime.attempt WHERE job_id = job.id)) FROM runtime.job WHERE id = {number}"""))

    def remade(number):
        """Return what job() tells of the job that replaced this one, or None."""
        found = value(f"""
            SELECT quote_literal(new.id) FROM runtime.job AS new JOIN runtime.job AS old
            ON new.occurrence_key = regexp_replace(old.occurrence_key, '1$', '2') WHERE old.id = {number}""")
        return found and job(found) or None

    def switch(stop):
        revision = int(value(f"SELECT revision FROM policy.control WHERE owner_id = {OWNER}"))
        return call_row(sign_in, "set_automation", b"session", stop, revision, uuid4()).outcome

    def expire(number):
        force(f"UPDATE runtime.job SET lease_expires_at = clock_timestamp() - interval '1 second' WHERE id = {number}")

    def lost(action):
        with pytest.raises(runner.LeaseLost):
            action()

    def finish(lease):
        lease.finish("done", "done", None, '{"by": "test"}')

    monkeypatch.setenv("PIP_PHASE1_DB_PORT", str(DB_PORT))
    monkeypatch.setenv("PIP_PHASE1_WORKER_PASSWORD", api_env["PIP_PHASE1_WORKER_PASSWORD"])
    monkeypatch.setenv("PIP_PHASE1_SIGN_IN_PASSWORD", api_env["PIP_PHASE1_SIGN_IN_PASSWORD"])
    # NullPool keeps no connection, so nothing has to be closed here.
    engine, sign_in = create_database_engine(WORKER_ROLE), create_database_engine(SIGN_IN_ROLE)
    monkeypatch.setattr(local_sink, "FOLDER", Path(api_env["PIP_LOCAL_FOLDER"]) / "notices")
    with ThreadPoolExecutor(2) as pool:
        yield SimpleNamespace(**locals())


@pytest.mark.parametrize("cluster", [PATCHED_BIN], indirect=True)
def test_job_claim_run_and_recover(cluster, monkeypatch, caplog, tmp_path):
    with made_up_jobs(cluster, monkeypatch) as made:
        # The notice that follows a finished import has its own test.
        monkeypatch.setattr(runner, "publish", lambda connection, job: None)
        sql, value, force, add_job, job, remade, switch, expire, lost, finish = (getattr(made, name) for name in (
            "sql", "value", "force", "add_job", "job", "remade", "switch", "expire", "lost", "finish"))
        engine, pool, api_env, client, admin_env = made.engine, made.pool, made.api_env, made.client, made.admin_env
        # Each job reads only the receipt that it names, for either owner, and runs once.
        mine, other = add_job(receipt=7), add_job(GUEST, GUEST_HOME, receipt=3)
        # One without its own receipt fails at once. A receipt of no rows is a good result.
        empty, strange = add_job(), add_job(kind="'unheard_of'")
        bad = [add_job(receipt=None, input=given) for given in (
            "'{}'", """'{"receipt_id": "x"}'""", f"jsonb_build_object('receipt_id', {uid(9999)})",
            f"jsonb_build_object('receipt_id', {other})")]
        assert [runner.run_next(engine) for _ in range(9)] == [True] * 8 + [False]
        for one in bad:
            assert job(one) == ["failed", 1, None, ["failed"]]
        assert value("SELECT count(*) FROM runtime.attempt WHERE reason_code = 'no_receipt'") == "4"
        assert job(mine) == ["done", 1, {"receipts": 1, "committed": 7}, ["done"]]
        assert job(other) == ["done", 1, {"receipts": 1, "committed": 3}, ["done"]]
        assert job(empty) == ["done", 1, {"receipts": 1, "committed": 0}, ["done"]]
        assert job(strange) == ["failed", 1, None, ["failed"]]

        # Two workers ask at once, twenty times. One gets the job. The next in line is by due time, then priority.
        for _ in range(20):
            one = add_job()
            leases = [lease for lease in pool.map(lambda _: runner.claim(engine), range(2)) if lease]
            assert [uid(int(str(lease.job_id)[-12:])) for lease in leases] == [one]
            leases[0].start()
            finish(leases[0])
        early, urgent, late = (add_job(due_at=f"now() - interval '{wait} minutes'", priority=priority)
                               for wait, priority in ((9, 0), (5, 1), (5, 0)))
        future = add_job(due_at="now() + interval '1 hour'")
        order = [runner.claim(engine) for _ in range(4)]
        assert [lease and f"'{lease.job_id}'" for lease in order] == [early, urgent, late, None]
        for lease in order[:3]:
            lease.start()
            finish(lease)
        assert job(future)[:2] == ["queued", 0]

        # A lease that has run out publishes nothing, before and after another worker has the job.
        slow = add_job()
        first = runner.claim(engine)
        first.start()
        expire(slow)
        for action in (first.renew, lambda: finish(first)):
            lost(action)
        assert runner.claim(engine) is None and job(slow) == ["running", 1, None, [None]]
        runner.sweep(engine)
        assert job(slow) == ["retry_wait", 1, None, ["lost"]]
        second = runner.claim(engine)
        assert (second.job_id, second.token) == (first.job_id, 2)
        second.start()
        for action in (first.renew, first.start, lambda: finish(first)):
            lost(action)
        finish(second)
        lost(lambda: finish(second))
        assert job(slow) == ["done", 2, {"by": "test"}, ["lost", "done"]]

        # A transaction that begins in time and writes too late keeps nothing either.
        tight = add_job()
        lease = runner.claim(engine)
        lease.start()
        for action in ("renew", "finish"):
            force(f"UPDATE runtime.job SET lease_expires_at = clock_timestamp() + interval '1500 ms' WHERE id = {tight}")

            def wait(connection, cursor, statement, *_):
                if "UPDATE runtime.job" in statement:
                    time.sleep(1.7)

            event.listen(engine, "before_cursor_execute", wait)
            try:
                lost(lease.renew if action == "renew" else lambda: finish(lease))
            finally:
                event.remove(engine, "before_cursor_execute", wait)
        assert job(tight) == ["running", 1, None, [None]]

        # A worker that stops before its first write is recovered too. The third loss is the last.
        runner.sweep(engine)
        for tries in (2, 3):
            assert runner.claim(engine).token == tries
            expire(tight)
            runner.sweep(engine)
        assert job(tight) == ["failed", 3, None, ["lost"]] and runner.claim(engine) is None

        # A publication that breaks off in the middle leaves nothing. The job then finishes once, ten times out of ten.
        def break_off(connection, cursor, statement, *_):
            if "UPDATE runtime.job" in statement:
                raise RuntimeError("The program stopped here.")

        for _ in range(10):
            broken = add_job(receipt=1)
            lease = runner.claim(engine)
            lease.start()
            event.listen(engine, "before_cursor_execute", break_off)
            try:
                with pytest.raises(RuntimeError):
                    finish(lease)
            finally:
                event.remove(engine, "before_cursor_execute", break_off)
            assert job(broken) == ["running", 1, None, [None]]
            expire(broken)
            runner.sweep(engine)
            assert runner.run_next(engine)
            assert job(broken) == ["done", 2, {"receipts": 1, "committed": 1}, ["lost", "done"]]

        # A database error is tried again later, three times at most.
        def fail(lease, job):
            with lease.bound() as connection:
                connection.exec_driver_sql("SELECT 1 / 0")

        monkeypatch.setitem(runner.KINDS, "import_summary", fail)
        weak = add_job()
        for tries, state in ((1, "retry_wait"), (2, "retry_wait"), (3, "failed")):
            assert runner.run_next(engine)
            assert job(weak)[:2] == [state, tries]
            force(f"UPDATE runtime.job SET due_at = now() WHERE id = {weak}")
        assert job(weak)[3] == ["retry", "retry", "failed"] and not runner.run_next(engine)

        # A mistake in one job ends that job at once and leaves the runner working.
        def mistake(lease, job):
            raise ValueError("private text")

        monkeypatch.setitem(runner.KINDS, "import_summary", mistake)
        wrong = add_job()
        caplog.clear()
        assert runner.run_next(engine) and job(wrong) == ["failed", 1, None, ["failed"]]
        assert "ValueError at app/runner.py:" in caplog.text and "private" not in caplog.text
        # A log that cannot be written changes nothing for the job.
        (tmp_path / "taken").write_text("")
        monkeypatch.setattr(error_log, "FOLDER", tmp_path / "taken")
        file, wrong = error_log.keep(runner.log, "runner"), add_job()
        assert runner.run_next(engine) and job(wrong) == ["failed", 1, None, ["failed"]]
        runner.log.removeHandler(file)

        # A long job keeps its lease while it works.
        def long(lease, job):
            force(f"UPDATE runtime.job SET lease_expires_at = clock_timestamp() + interval '3 seconds' "
                  f"WHERE id = '{lease.job_id}'")
            time.sleep(4)
            return *runner.DONE, "{}"

        monkeypatch.setitem(runner.KINDS, "import_summary", long)
        monkeypatch.setattr(runner, "RENEW_SECONDS", 1)
        lasting = add_job()
        assert runner.run_next(engine) and job(lasting) == ["done", 1, {}, ["done"]]
        monkeypatch.setitem(runner.KINDS, "import_summary", runner.import_summary)
        monkeypatch.setattr(runner, "RENEW_SECONDS", 20)

        # A stop waits for a publication that is under way. Then it keeps waiting jobs out of the queue without
        # using a try, and ends a running one.
        sql(insert("identity.session", id=uid(70), account_id=OWNER, membership_id=uid(21),
                   token_hash="sha256('session')", auth_level=2, generation=1, password_verified_at="now()",
                   code_verified_at="now()", seen_at="now()", expires_at="now() + interval '1 hour'"))
        running, other = add_job(receipt=4), add_job(GUEST, GUEST_HOME)
        lease = runner.claim(engine)
        assert f"'{lease.job_id}'" == running
        lease.start()
        waiting = add_job()
        with lease.bound():
            stopping = pool.submit(switch, True)
            wait_for(sql, "wait_event_type = 'Lock' AND usename = 'pip_sign_in'", 40)
        assert stopping.result(20) == "done"
        lost(lambda: finish(lease))
        assert runner.run_next(engine) and job(other)[0] == "done"  # The other owner's work goes on.
        runner.sweep(engine)
        assert not runner.run_next(engine) and job(waiting)[:2] == ["queued", 0]

        # After a restart the earlier lease is still live, but its authority has passed. Both jobs are made again once.
        assert switch(False) == "done"
        for action in (lease.renew, lambda: finish(lease)):
            lost(action)
        assert not runner.run_next(engine)
        runner.sweep(engine)
        assert job(waiting)[0] == "cancelled" and remade(waiting)[:2] == ["queued", 0]
        assert job(running)[0] == "running" and remade(running) is None
        expire(running)
        runner.sweep(engine)
        assert job(running) == ["cancelled", 1, None, ["lost"]]
        assert [runner.run_next(engine) for _ in range(3)] == [True, True, False]
        assert remade(waiting)[0] == "done"
        assert remade(running) == ["done", 1, {"receipts": 1, "committed": 4}, ["done"]]

        # A recovery of the account ends the person's own work for good: what waits, and what a lost worker leaves
        # later. A stop in between changes nothing. New work, and that of a service, goes on.
        left = add_job()
        lease = runner.claim(engine)
        lease.start()
        waits, service = add_job(), add_job(principal_id="NULL", grant_id=GRANT)
        sql(f"SELECT identity.end_authority({OWNER}, 'operator', 'identity.recovery', false)")
        lost(lambda: finish(lease))
        runner.sweep(engine)
        assert job(waits)[0] == job(service)[0] == "cancelled" and job(left)[0] == "running"
        assert remade(waits) is None and remade(service)[:2] == ["queued", 0]
        force(f"UPDATE policy.control SET authority_generation = authority_generation + 1 WHERE owner_id = {OWNER}")
        expire(left)
        fresh = add_job()
        runner.sweep(engine)
        assert job(left) == ["cancelled", 1, None, ["lost"]] and remade(left) is None
        assert [runner.run_next(engine) for _ in range(3)] == [True, True, False] and job(fresh)[0] == "done"
        # The scheduler makes a job again without the right to read what is in any job.
        assert "permission denied" in run(*client, "-c", "SET ROLE pip_schedule_dispatcher; "
                                          "SELECT input FROM runtime.job", env=admin_env, check=False).stderr

        # Work of a passed authority is never claimed. It is made again only for a live person or grant, and never
        # after a privacy change.
        private = add_job()
        force(f"UPDATE policy.control SET privacy_generation = privacy_generation + 1 WHERE owner_id = {OWNER}")
        ended_grant = uid(6)
        sql(insert('policy."grant"', id=ended_grant, owner_id=OWNER, workspace_id=HOME, service_key="'job_runner'",
                   purpose="'import_summary'", target_kind="'identity.workspace'", target_ref=HOME, revision=2,
                   valid_from="now()"))
        live = add_job(principal_id="NULL", grant_id=GRANT, priority=3)
        ended = add_job(principal_id="NULL", grant_id=ended_grant)
        gone = add_job(GUEST, GUEST_HOME)
        force(f"UPDATE policy.\"grant\" SET revoked_at = now() WHERE id = {ended_grant}; "
              f"UPDATE identity.account SET state = 'disabled' WHERE id = {GUEST}; "
              "UPDATE policy.control SET authority_generation = authority_generation + 1")
        assert not runner.run_next(engine)
        list(pool.map(lambda _: runner.sweep(engine), range(2)))
        runner.sweep(engine)
        assert [job(one)[0] for one in (private, live, ended, gone)] == ["cancelled"] * 4
        assert [remade(one) for one in (private, ended, gone)] == [None] * 3
        assert remade(live) == ["queued", 0, None, []]
        assert value(f"SELECT count(*) FROM runtime.job AS new JOIN runtime.job AS old ON old.id = {live} "
                     "AND (new.priority, new.due_at, new.grant_id) = (old.priority, old.due_at, old.grant_id)") == "2"
        assert runner.run_next(engine) and not runner.run_next(engine) and remade(live)[0] == "done"
        assert value("SELECT string_agg(refresh_generation::text, ' ' ORDER BY refresh_generation), "
                     "bool_and(occurrence_key ~ ('/' || refresh_generation || '$')) "
                     "FROM runtime.job WHERE refresh_generation > 1") == "2 2 2 2 2 3|t"  # One of them is below.
        assert job(future)[0] == remade(future)[0] == "cancelled"  # Made again after the stop, not after the other.
        assert value("SELECT string_agg(use_case, ' ' ORDER BY occurred_at) FROM runtime.audit_event "
                     "WHERE use_case LIKE 'automation.%'") == "automation.stop automation.restart"

        # A schedule that slept for three days makes one job for the newest day, and asking again makes none.
        schedule, timer = uid(60), uid(7)
        monkeypatch.setitem(runner.KINDS, "made_up_run", lambda lease, job: (*runner.DONE, "{}"))
        sql(insert('policy."grant"', id=timer, owner_id=OWNER, workspace_id=HOME, service_key="'job_runner'",
                   purpose="'made_up_run'", target_kind="'identity.workspace'", target_ref=HOME, valid_from="now()"))
        sql(insert("runtime.schedule", id=schedule, owner_id=OWNER, workspace_id=HOME, kind="'made_up_run'",
                   period_rule="'daily 00:00'", time_zone="'Asia/Kolkata'", grant_id=timer, enabled="true",
                   due_at="(date_trunc('day', now() AT TIME ZONE 'Asia/Kolkata') - interval '3 days') "
                          "AT TIME ZONE 'Asia/Kolkata'"))
        made = f"SELECT count(*) FROM runtime.job WHERE schedule_id = {schedule}"
        ready = f"SELECT due_at <= now() FROM runtime.schedule WHERE id = {schedule}"
        for blocked, back in (
            (f"UPDATE policy.control SET stopped = true WHERE owner_id = {OWNER}",
             f"UPDATE policy.control SET stopped = false WHERE owner_id = {OWNER}"),
            (f'UPDATE policy."grant" SET revoked_at = now() WHERE id = {timer}',
             f'UPDATE policy."grant" SET revoked_at = NULL WHERE id = {timer}'),
            (f"UPDATE policy.\"grant\" SET purpose = 'other' WHERE id = {timer}",
             f"UPDATE policy.\"grant\" SET purpose = 'made_up_run' WHERE id = {timer}"),
        ):
            force(blocked)
            runner.sweep(engine)
            assert (value(made), value(ready)) == ("0", "t"), blocked
            force(back)
        # A routine that fails does not hold up the one after it.
        sql("REVOKE EXECUTE ON FUNCTION runtime.recover_jobs() FROM pip_worker")
        list(pool.map(lambda _: runner.sweep(engine), range(2)))
        sql("GRANT EXECUTE ON FUNCTION runtime.recover_jobs() TO pip_worker")
        assert "runtime.recover_jobs() failed: InsufficientPrivilege" in caplog.text
        assert (value(made), value(ready)) == ("1", "f")
        assert value(f"SELECT period_key = (now() AT TIME ZONE 'Asia/Kolkata')::date::text, principal_id IS NULL "
                     f"FROM runtime.job WHERE schedule_id = {schedule}") == "t|t"
        assert value("SELECT reason_code FROM runtime.audit_event WHERE use_case = 'schedule.missed'") == "missed_3"
        force(f"UPDATE runtime.schedule SET due_at = now() WHERE id = {schedule}")
        runner.sweep(engine)
        assert value(made) == "1" and runner.run_next(engine) and not runner.run_next(engine)
        assert value(f"SELECT state FROM runtime.job WHERE schedule_id = {schedule}") == "done"

        # A lost job runs again within two minutes of the end of its lease, whether the runner is idle or busy. The clock
        # is made up. The lease ends just after a sweep, and the second job crosses the time of the next one.
        for lengths in ([], [29.9, 80, 1, 1, 1, 1]):
            lapsed = add_job()
            runner.claim(engine)
            for _ in lengths:
                add_job()
            left, again = iter(lengths), []

            def lose():
                if job(lapsed)[0] == "running" and stop.now == 0:
                    expire(lapsed)
                    force(f"UPDATE runtime.schedule SET due_at = now() WHERE id = {schedule}")

            class Clock(Event):
                now = 0

                def wait(self, seconds):
                    lose()
                    self.now += seconds

            def busy(lease, job_input):
                if f"'{lease.job_id}'" == lapsed:
                    again.append((stop.now, value(ready)))
                    stop.set()
                else:
                    lose()
                    stop.now += next(left)
                return *runner.DONE, "{}"

            stop = Clock()
            with monkeypatch.context() as patch:
                patch.setitem(runner.KINDS, "import_summary", busy)
                patch.setattr(runner, "monotonic", lambda: stop.now)
                runner.run(engine, stop)
            assert again == [(109.9 if lengths else 30, "f")] and job(lapsed)[:2] == ["done", 2]
            while runner.run_next(engine):
                pass

        # The real program is killed while it works. Started again, it finishes the job once.
        def start():
            return subprocess.Popen([sys.executable, "-B", "-m", "app.runner"], cwd=ROOT, env=api_env,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        def until(number, state):
            deadline = time.monotonic() + 40
            while job(number)[0] != state:
                assert time.monotonic() < deadline, job(number)
                time.sleep(0.3)

        killed, kept = add_job(receipt=5), tmp_path / "logs" / "runner.log"
        with held(client, admin_env, sql, "LOCK TABLE ingest.receipt IN ACCESS EXCLUSIVE MODE"):
            process = start()
            try:
                # The first sweep looks at receipts too and gives up after a while. Wait for the job itself.
                wait_for(sql, "wait_event_type = 'Lock' AND usename = 'pip_worker' "
                              "AND query LIKE '%committed_count%'", 40)
            finally:
                process.kill()
                process.wait()
        assert job(killed) == ["running", 1, None, [None]]
        expire(killed)
        process = start()
        try:
            until(killed, "done")
            deadline = time.monotonic() + 10
            while f"Job {killed[1:-1]} import_summary: done." not in kept.read_text(encoding="utf-8"):
                assert time.monotonic() < deadline
                time.sleep(0.2)
        finally:
            process.kill()
            process.wait()
        final = job(killed)
        assert final == ["done", 2, {"receipts": 1, "committed": 5}, ["lost", "done"]]
        runner.sweep(engine)
        while runner.run_next(engine):  # The real program also queued the notice.
            pass
        assert job(killed) == final

        # Scopes are removed an hour after they end.
        force("UPDATE identity.transaction_scope SET expires_at = now() - interval '2 hours'")
        runner.sweep(engine)
        assert value("SELECT count(*) FROM identity.transaction_scope") == "0"
