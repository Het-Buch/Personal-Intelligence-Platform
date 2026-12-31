"""Deliver made-up notices once, whatever stops the program and wherever it stops."""

import json

import pytest

from app import local_sink, runner
from test_phase1_jobs import GRANT, GUEST, GUEST_HOME, HOME, OWNER, made_up_jobs
from test_phase1_startup import PATCHED_BIN, assert_refused, cluster, insert, uid


class Stopped(BaseException):
    """The program ends here. No handler of the runner may catch this."""


@pytest.mark.parametrize("cluster", [PATCHED_BIN], indirect=True)
def test_a_notice_is_sent_at_most_once(cluster, monkeypatch, caplog):
    with made_up_jobs(cluster, monkeypatch) as made:
        sql, value, force, add_job, job, switch, expire, engine, client, admin_env = (getattr(made, name) for name in (
            "sql", "value", "force", "add_job", "job", "switch", "expire", "engine", "client", "admin_env"))
        folder = local_sink.FOLDER

        def notice(receipt):
            """Return the state of the notice for this receipt and of each attempt, and how many files say it."""
            found = json.loads(value(f"""
                SELECT jsonb_build_array(o.state, (SELECT COALESCE(jsonb_agg(d.state ORDER BY attempt_no), '[]')
                    FROM runtime.delivery AS d WHERE d.outbox_id = o.id),
                    (SELECT COALESCE(jsonb_agg(d.attempt_key), '[]') FROM runtime.delivery AS d
                     WHERE d.outbox_id = o.id))
                FROM runtime.outbox AS o WHERE o.event_key = 'receipt/' || {receipt}"""))
            files = [folder / f"{key}.txt" for key in found.pop()]
            return *found, sum(file.exists() and b"import is done" in file.read_bytes() for file in files)

        def delivery(receipt):
            """Return the ID of the newest delivery job for this receipt."""
            return value(f"""
                SELECT quote_literal(id) FROM runtime.job WHERE kind = 'local_delivery'
                AND input ->> 'receipt_id' = {receipt} ORDER BY refresh_generation DESC LIMIT 1""")

        def published(person=OWNER, home=HOME, **values):
            """Finish an import job, before any notice that waits already, so that its own notice waits."""
            receipt = add_job(person, home, receipt=2, due_at="now() - interval '1 day'", **values)
            assert runner.run_next(engine) and job(receipt)[0] == "done"
            return receipt

        def again(receipt):
            """Let the lease of a stopped worker end, or a wait pass, and run the delivery."""
            force(f"UPDATE runtime.job SET lease_expires_at = now() - interval '1 second' "
                  f"WHERE id = {delivery(receipt)} AND state = 'running'")
            runner.sweep(engine)
            force(f"UPDATE runtime.job SET due_at = now() WHERE id = {delivery(receipt)} AND state = 'retry_wait'")
            return runner.run_next(engine)

        def stop_at(name, before=True):
            """Run the next job with a program that ends before or after this step of the sink."""
            real = getattr(local_sink, name)

            def step(*arguments):
                if not before:
                    real(*arguments)
                raise Stopped

            with monkeypatch.context() as patch, pytest.raises(Stopped):
                patch.setattr(local_sink, name, step)
                runner.run_next(engine)

        # One import makes one notice for its own person. A repeated import job makes no second one.
        mine, other = published(), published(GUEST, GUEST_HOME)
        assert notice(mine) == notice(other) == ("pending", [], 0)
        assert runner.run_next(engine) and runner.run_next(engine) and not runner.run_next(engine)
        assert notice(mine) == notice(other) == ("delivered", ["delivered"], 1)
        assert job(delivery(mine)) == ["done", 1, {"notice": "delivered"}, ["done"]]
        assert "Rows kept: 2." in next(folder.glob("*.txt")).read_text() and not list(folder.glob("*.draft"))
        repeat = add_job(receipt=None, input=f"jsonb_build_object('receipt_id', {mine})")
        assert runner.run_next(engine) and job(repeat)[0] == "done" and not runner.run_next(engine)
        assert value("SELECT count(*) FROM runtime.job WHERE input ->> 'outbox_id' IS NOT NULL") == "2"
        # A service may run the import job, but has no right to a notice.
        service = published(principal_id="NULL", grant_id=GRANT)
        assert not runner.run_next(engine)
        assert value(f"SELECT count(*) FROM runtime.outbox WHERE event_key = 'receipt/' || {service}") == "0"

        # The program stops after the attempt is on record. Before the file: a new attempt sends it, once.
        # After the file: the first attempt is found, and nothing is sent again.
        early = published()
        stop_at("send")
        assert notice(early) == ("released", ["released"], 0)
        assert again(early) and notice(early) == ("delivered", ["failed", "delivered"], 1)
        late = published()
        stop_at("send", before=False)
        assert notice(late) == ("released", ["released"], 1)
        assert again(late) and notice(late) == ("delivered", ["delivered"], 1)
        assert job(delivery(late)) == ["done", 2, {"notice": "delivered"}, ["lost", "done"]]

        # It stops before and after the look as well. Then the third and last try of the job still ends well.
        for before in (True, False):
            twice = published()
            stop_at("send")
            expire(delivery(twice))
            runner.sweep(engine)
            stop_at("look_up", before)
            assert notice(twice) == ("unknown", ["unknown"], 0)
            assert again(twice) and notice(twice) == ("delivered", ["failed", "delivered"], 1)

        # A worker that slept through all of this wakes up and tries to send its old attempt. It cannot.
        asleep, held = published(), {}

        def sleep(key, text):
            held.update(key=key, text=text)
            raise Stopped

        with monkeypatch.context() as patch, pytest.raises(Stopped):
            patch.setattr(local_sink, "send", sleep)
            runner.run_next(engine)
        assert again(asleep) and local_sink.send(**held) is False
        assert notice(asleep) == ("delivered", ["failed", "delivered"], 1)

        # The folder cannot be used. The outcome stays unknown and nothing is sent, until a look gives proof.
        blocked = published()
        (folder / "taken").write_text("")
        with monkeypatch.context() as patch:
            patch.setattr(local_sink, "FOLDER", folder / "taken")
            assert runner.run_next(engine) and notice(blocked) == ("unknown", ["unknown"], 0)
            assert job(delivery(blocked)) == ["retry_wait", 1, None, ["retry"]]
        assert again(blocked) and notice(blocked) == ("delivered", ["failed", "delivered"], 1)
        # When it never works, the job ends after three tries and the notice says that nobody knows.
        never = published()
        with monkeypatch.context() as patch:
            patch.setattr(local_sink, "FOLDER", folder / "taken")
            assert runner.run_next(engine) and again(never) and again(never) and not again(never)
        assert job(delivery(never)) == ["failed", 3, None, ["retry", "retry", "failed"]]
        assert notice(never) == ("unknown", ["unknown"], 0)

        # A file with anything else in it proves nothing, whether it can be read as text or not.
        for wrong in (b"Your import is done. Rows kept: 3.\n", b"\xff\x00"):
            damaged = published()
            stop_at("send", before=False)
            sent_key = value(f"SELECT attempt_key FROM runtime.delivery WHERE state = 'released'")
            (folder / f"{sent_key}.txt").write_bytes(wrong)
            assert again(damaged) and again(damaged) and not again(damaged)
            assert job(delivery(damaged))[0] == "failed" and notice(damaged)[:2] == ("unknown", ["unknown"])
            assert (folder / f"{sent_key}.txt").read_bytes() == wrong

        # Each attempt is proved to have failed. After the third one there is no other.
        def refuse(key, text):
            raise PermissionError

        failing = published()
        with monkeypatch.context() as patch:
            patch.setattr(local_sink, "send", refuse)
            assert runner.run_next(engine) and notice(failing) == ("pending", ["failed"], 0)
            assert again(failing) and again(failing) and not again(failing)
        assert notice(failing) == ("failed", ["failed"] * 3, 0)
        assert value(f"SELECT reason_code FROM runtime.attempt WHERE job_id = {delivery(failing)} "
                     "AND outcome = 'failed'") == "not_sent"

        # A stop between the import and its notice only delays it. The restart makes the delivery job again.
        sql(insert("identity.session", id=uid(70), account_id=OWNER, membership_id=uid(21),
                   token_hash="sha256('session')", auth_level=2, generation=1, password_verified_at="now()",
                   code_verified_at="now()", seen_at="now()", expires_at="now() + interval '1 hour'"))
        # The sweeps go on during the stop and must not close it, nor a notice whose sending was cut off.
        halfway = published()
        stop_at("send", before=False)
        paused = published()
        assert switch(True) == "done"
        expire(delivery(halfway))
        runner.sweep(engine)
        assert notice(paused) == ("pending", [], 0) and notice(halfway) == ("released", ["released"], 1)
        assert not runner.run_next(engine) and switch(False) == "done"
        runner.sweep(engine)
        assert runner.run_next(engine) and runner.run_next(engine)
        assert notice(paused) == notice(halfway) == ("delivered", ["delivered"], 1)

        # A recovery of the account ends a notice that waits. One that may have been sent becomes unknown.
        waits = published()
        force(f"UPDATE runtime.job SET due_at = now() + interval '1 hour' WHERE id = {delivery(waits)}")
        open_one = published()
        stop_at("send", before=False)
        sql(f"SELECT identity.end_authority({OWNER}, 'operator', 'identity.recovery', false)")
        expire(delivery(open_one))
        runner.sweep(engine)
        assert notice(waits) == ("suppressed", [], 0) and notice(open_one) == ("unknown", ["unknown"], 1)
        # A notice whose job lost its lease three times ends too.
        lost_job = published()
        for _ in range(3):
            assert runner.claim(engine)
            expire(delivery(lost_job))
            runner.sweep(engine)
        assert notice(lost_job) == ("failed", [], 0) and not runner.run_next(engine)

        # A notice that is out of date is not sent.
        old = published()
        force("UPDATE runtime.outbox SET expires_at = now() WHERE state = 'pending'")
        assert runner.run_next(engine) and notice(old) == ("suppressed", [], 0)
        assert job(delivery(old))[2] == {"notice": "suppressed"}

        # What was sent cannot be sent again or rewritten.
        sent = f"(SELECT id FROM runtime.outbox WHERE event_key = 'receipt/' || {mine})"
        assert_refused(client, admin_env, [
            (f"UPDATE runtime.outbox SET state = 'pending' WHERE id = {sent}", "23514"),
            (f"UPDATE runtime.outbox SET event_key = 'x' WHERE id = {sent}", "23514"),
            (f"UPDATE runtime.delivery SET state = 'released', completed_at = NULL WHERE outbox_id = {sent}", "23514"),
            (f"UPDATE runtime.delivery SET attempt_key = gen_random_uuid() WHERE outbox_id = {sent}", "23514"),
            ("INSERT INTO runtime.delivery (owner_id, workspace_id, outbox_id, attempt_no, attempt_key, channel) "
             f"VALUES ({OWNER}, {HOME}, {sent}, 2, gen_random_uuid(), 'local_file')", "23505"),
        ])
        assert "Rows kept" not in caplog.text
