"""Claim, run and recover made-up jobs of two owners in a disposable database."""

from concurrent.futures import ThreadPoolExecutor
import json
import subprocess
import sys
import time

import pytest
from sqlalchemy import event

from app import runner
from app.database import ROOT, WORKER_ROLE, create_database_engine
from test_phase1_startup import DB_PORT, PATCHED_BIN, cluster, held, insert, run, uid, wait_for


OWNER, GUEST, HOME, GUEST_HOME, GRANT = (uid(number) for number in range(1, 6))
ENCODED = "'$argon2id$v=19$m=65536,t=3,p=4$" + "A" * 22 + "$" + "A" * 43 + "'"


@pytest.mark.parametrize("cluster", [PATCHED_BIN], indirect=True)
def test_job_claim_run_and_recover(cluster, monkeypatch, caplog):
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

    def add_job(person=OWNER, home=HOME, receipt=None, **values):
        """Queue a job, with a receipt that names it when a count is given."""
        number = next(numbers)
        sql(insert("runtime.job", **{
            "id": uid(number), "owner_id": person, "workspace_id": home, "kind": "'import_summary'",
            "occurrence_key": f"'{number}'", "period_key": "'x'", "principal_id": person, "authority_generation": 1,
            "privacy_generation": 1, "input_revision": 1, "input": "'{}'", "due_at": "now()", **values}))
        if receipt is not None:
            sql(insert("ingest.receipt", owner_id=person, workspace_id=home,
                       batch_id=uid(51 if person == OWNER else 52), preview_revision=number,
                       selection_hash="sha256('x')", committed_count=receipt, job_id=uid(number)))
        return uid(number)

    def job(number):
        """Return the state, the tries, the result and the outcome of each attempt."""
        return json.loads(value(f"""
            SELECT jsonb_build_array(state, attempts, result,
                (SELECT COALESCE(jsonb_agg(outcome ORDER BY lease_token), '[]')
                FROM runtime.attempt WHERE job_id = job.id)) FROM runtime.job WHERE id = {number}"""))

    def expire(number):
        force(f"UPDATE runtime.job SET lease_expires_at = clock_timestamp() - interval '1 second' WHERE id = {number}")

    def lost(action):
        with pytest.raises(runner.LeaseLost):
            action()

    def finish(lease):
        lease.finish("done", "done", None, '{"by": "test"}')

    monkeypatch.setenv("PIP_PHASE1_DB_PORT", str(DB_PORT))
    monkeypatch.setenv("PIP_PHASE1_WORKER_PASSWORD", api_env["PIP_PHASE1_WORKER_PASSWORD"])
    engine = create_database_engine(WORKER_ROLE)
    pool = ThreadPoolExecutor(2)
    try:
        # Each job reads only the receipt that names it, for either owner, and runs once.
        mine, other = add_job(receipt=7), add_job(GUEST, GUEST_HOME, receipt=3)
        empty, strange = add_job(), add_job(kind="'unheard_of'")
        assert [runner.run_next(engine) for _ in range(5)] == [True] * 4 + [False]
        assert job(mine) == ["done", 1, {"receipts": 1, "committed": 7}, ["done"]]
        assert job(other) == ["done", 1, {"receipts": 1, "committed": 3}, ["done"]]
        assert job(empty) == ["done", 1, {"receipts": 0, "committed": 0}, ["done"]]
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
        assert "ValueError" in caplog.text and "private" not in caplog.text

        # A long job keeps its lease while it works.
        def long(lease, job):
            force(f"UPDATE runtime.job SET lease_expires_at = clock_timestamp() + interval '3 seconds' "
                  f"WHERE id = '{lease.job_id}'")
            time.sleep(4)
            return "{}"

        monkeypatch.setitem(runner.KINDS, "import_summary", long)
        monkeypatch.setattr(runner, "RENEW_SECONDS", 1)
        lasting = add_job()
        assert runner.run_next(engine) and job(lasting) == ["done", 1, {}, ["done"]]
        monkeypatch.undo()
        monkeypatch.setenv("PIP_PHASE1_DB_PORT", str(DB_PORT))
        monkeypatch.setenv("PIP_PHASE1_WORKER_PASSWORD", api_env["PIP_PHASE1_WORKER_PASSWORD"])

        # A stop keeps waiting jobs out of the queue without using a try, and ends a running one.
        running, other = add_job(), add_job(GUEST, GUEST_HOME)
        lease = runner.claim(engine)
        assert f"'{lease.job_id}'" == running
        lease.start()
        waiting = add_job()
        force(f"UPDATE policy.control SET stopped = true WHERE owner_id = {OWNER}")
        lost(lambda: finish(lease))
        assert runner.run_next(engine) and job(other)[0] == "done"  # The other owner's work goes on.
        assert not runner.run_next(engine) and job(waiting)[:2] == ["queued", 0]
        expire(running)
        runner.sweep(engine)
        force(f"UPDATE policy.control SET stopped = false WHERE owner_id = {OWNER}")
        assert [runner.run_next(engine) for _ in range(3)] == [True, True, False]
        # Work of a passed authority, of a disabled person or of a privacy change is never claimed.
        old = [add_job(authority_generation=2), add_job(privacy_generation=2)]
        force(f"UPDATE identity.account SET state = 'disabled' WHERE id = {GUEST}")
        old.append(add_job(GUEST, GUEST_HOME))
        assert not runner.run_next(engine) and [job(one)[:2] for one in old] == [["queued", 0]] * 3

        # A schedule that slept for three days makes one job for the newest day, and asking again makes none.
        schedule = uid(60)
        sql(insert("runtime.schedule", id=schedule, owner_id=OWNER, workspace_id=HOME, kind="'import_summary'",
                   period_rule="'daily 00:00'", time_zone="'Asia/Kolkata'", grant_id=GRANT, enabled="true",
                   due_at="(date_trunc('day', now() AT TIME ZONE 'Asia/Kolkata') - interval '3 days') "
                          "AT TIME ZONE 'Asia/Kolkata'"))
        made = f"SELECT count(*) FROM runtime.job WHERE schedule_id = {schedule}"
        ready = f"SELECT due_at <= now() FROM runtime.schedule WHERE id = {schedule}"
        for blocked, back in (
            (f"UPDATE policy.control SET stopped = true WHERE owner_id = {OWNER}",
             f"UPDATE policy.control SET stopped = false WHERE owner_id = {OWNER}"),
            ('UPDATE policy."grant" SET revoked_at = now()', 'UPDATE policy."grant" SET revoked_at = NULL'),
            ("UPDATE policy.\"grant\" SET purpose = 'other'", "UPDATE policy.\"grant\" SET purpose = 'import_summary'"),
        ):
            force(blocked)
            runner.sweep(engine)
            assert (value(made), value(ready)) == ("0", "t"), blocked
            force(back)
        list(pool.map(lambda _: runner.sweep(engine), range(2)))
        assert (value(made), value(ready)) == ("1", "f")
        assert value(f"SELECT period_key = (now() AT TIME ZONE 'Asia/Kolkata')::date::text, principal_id IS NULL "
                     f"FROM runtime.job WHERE schedule_id = {schedule}") == "t|t"
        assert value("SELECT reason_code FROM runtime.audit_event WHERE use_case = 'schedule.missed'") == "missed_3"
        force(f"UPDATE runtime.schedule SET due_at = now() WHERE id = {schedule}")
        runner.sweep(engine)
        assert value(made) == "1" and runner.run_next(engine) and not runner.run_next(engine)
        assert value(f"SELECT state FROM runtime.job WHERE schedule_id = {schedule}") == "done"

        # The real program is killed while it works. Started again, it finishes the job once.
        def start():
            return subprocess.Popen([sys.executable, "-B", "-m", "app.runner"], cwd=ROOT, env=api_env,
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        def until(number, state):
            deadline = time.monotonic() + 40
            while job(number)[0] != state:
                assert time.monotonic() < deadline, job(number)
                time.sleep(0.3)

        killed = add_job(receipt=5)
        with held(client, admin_env, sql, "LOCK TABLE ingest.receipt IN ACCESS EXCLUSIVE MODE"):
            process = start()
            try:
                wait_for(sql, "wait_event_type = 'Lock' AND usename = 'pip_worker'", 40)
            finally:
                process.kill()
                process.wait()
        assert job(killed) == ["running", 1, None, [None]]
        expire(killed)
        process = start()
        try:
            until(killed, "done")
        finally:
            process.kill()
            process.wait()
        final = job(killed)
        assert final == ["done", 2, {"receipts": 1, "committed": 5}, ["lost", "done"]]
        runner.sweep(engine)
        assert not runner.run_next(engine) and job(killed) == final

        # Scopes are removed an hour after they end.
        force("UPDATE identity.transaction_scope SET expires_at = now() - interval '2 hours'")
        runner.sweep(engine)
        assert value("SELECT count(*) FROM identity.transaction_scope") == "0"
    finally:
        pool.shutdown()
        engine.dispose()
