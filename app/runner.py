"""Run one job at a time. Every read and write first proves the lease of the job."""

from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from hashlib import sha256
import json
import logging
import random
import secrets
import signal
from threading import Event, Thread
from time import monotonic
from uuid import uuid4

from sqlalchemy.exc import DBAPIError

from app import local_sink, secret_store
from app.database import WORKER_ROLE, create_database_engine
from app.deletion import delete_sources
from app.error_log import keep, show, trace


MAX_ATTEMPTS = 3
MAX_SENDS = 3
NEWEST_BACKUP = "backup/newest"
DONE = "done", "done", None
RENEW_SECONDS = 20
LOOK_SECONDS = 10
SWEEP_SECONDS = 30
MAX_REFRESHED = 50  # In one sweep. The rest wait for the next one, so that the queue is not held up.
log = logging.getLogger("pip.runner")


class LeaseLost(Exception):
    """Another worker may have the job now, or its authority has ended. Nothing was kept."""


class CannotRun(Exception):
    """This job can never succeed. The reason is a fixed code without private values."""


class TryAgain(Exception):
    """This job may succeed later. The reason is a fixed code without private values."""


class Lease:
    """A claimed job. The proof stays in this process and the database keeps only its hash."""

    def __init__(self, engine, job_id, kind: str, token: int, proof: bytes):
        self.engine, self.job_id, self.kind, self.token, self.proof = engine, job_id, kind, token, proof

    @contextmanager
    def bound(self):
        """Open one short transaction for this job. It holds the job and the stop switch, so do slow work outside."""
        try:
            with self.engine.begin() as connection:
                connection.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
                connection.exec_driver_sql("SELECT identity.bind_job(%s, %s)", (self.job_id, self.proof))
                yield connection
        except DBAPIError as error:
            if getattr(error.orig, "sqlstate", None) == "28000":
                raise LeaseLost from None
            raise

    def _change(self, connection, assignments: str, values: dict) -> None:
        """Change the job only while this lease is live. This must be the last write of its transaction."""
        changed = connection.exec_driver_sql(
            f"UPDATE runtime.job SET {assignments} WHERE id = %(job)s AND lease_token = %(token)s "  # nosec B608
            "AND state = 'running' AND lease_expires_at > clock_timestamp()",
            {**values, "job": self.job_id, "token": self.token}).rowcount
        if changed != 1:
            raise LeaseLost

    def start(self) -> dict:
        """Record the attempt before any work and return what the job may know."""
        with self.bound() as connection:
            connection.exec_driver_sql(
                "INSERT INTO runtime.attempt (job_id, lease_token) VALUES (%s, %s)", (self.job_id, self.token))
            return dict(connection.exec_driver_sql(
                "SELECT period_key, input_revision, input, attempts FROM runtime.job").mappings().one())

    def hold(self, connection) -> None:
        """Renew the lease, or undo this transaction. This must be its last write."""
        self._change(connection, "lease_expires_at = clock_timestamp() + interval '60 seconds'", {})

    def renew(self) -> None:
        with self.bound() as connection:
            self.hold(connection)

    def finish(self, state: str, outcome: str, reason: str | None = None, result: str | None = None,
               delay: float = 0, also=None) -> None:
        """Keep the outcome, the result and what else belongs to them together, or nothing."""
        with self.bound() as connection:
            connection.exec_driver_sql("""
                UPDATE runtime.attempt SET finished_at = clock_timestamp(), outcome = %s, reason_code = %s
                WHERE lease_token = %s AND finished_at IS NULL
            """, (outcome, reason, self.token))
            if also:
                also(connection)
            self._change(connection, "state = %(state)s, result = %(result)s::jsonb, lease_expires_at = NULL, "
                         "lease_proof_hash = NULL, due_at = clock_timestamp() + %(delay)s * interval '1 second'",
                         {"state": state, "result": result, "delay": delay})


def import_summary(lease: Lease, job: dict) -> tuple:
    """Finish with the counts of the import receipt that this job names, and a notice about it."""
    with lease.bound() as connection:
        # The database shows this job one receipt at most: the one that it names, in its own workspace.
        counts = connection.exec_driver_sql(
            "SELECT jsonb_build_object('receipts', 1, 'committed', committed_count)::text FROM ingest.receipt"
        ).scalar_one_or_none()
    if counts is None:
        raise CannotRun("no_receipt")
    return *DONE, counts, 0, lambda connection: publish(connection, job)


def publish(connection, job: dict) -> None:
    """Write one notice for a receipt with rows and queue its delivery. A repeated job finds the first notice.

    The same file again keeps no row, so it has nothing new to say.
    """
    receipt, notice = job["input"]["receipt_id"], uuid4()
    # Only the job of a person makes a notice. A service needs its own grant for a delivery first.
    added = connection.exec_driver_sql("""
        INSERT INTO runtime.outbox (id, event_key, consumer, purpose, result_revision, payload_ref)
        SELECT %(id)s, 'receipt/' || %(receipt)s::text, 'owner', 'import_done', %(revision)s, %(receipt)s::text
        WHERE identity.scope_principal() IS NOT NULL AND (SELECT committed_count FROM ingest.receipt) > 0
        ON CONFLICT DO NOTHING
    """, {"id": notice, "receipt": receipt, "revision": job["input_revision"]}).rowcount
    if added:
        connection.exec_driver_sql("""
            INSERT INTO runtime.job (id, kind, occurrence_key, period_key, input_revision, input)
            VALUES (%s, 'local_delivery', %s, 'once', 1, %s)
        """, (uuid4(), f"{notice}/1", json.dumps({"receipt_id": receipt, "outbox_id": str(notice)})))


def _move(connection, notice: str, state: str, attempt=None, attempt_state: str | None = None) -> None:
    """Change the state of the notice and of its last attempt. The database refuses a move that is not allowed."""
    if attempt:
        connection.exec_driver_sql("""
            UPDATE runtime.delivery SET state = %(state)s,
                completed_at = CASE WHEN %(state)s IN ('delivered', 'failed') THEN clock_timestamp() END
            WHERE id = %(id)s
        """, {"state": attempt_state or state, "id": attempt})
    connection.exec_driver_sql("UPDATE runtime.outbox SET state = %s WHERE id = %s", (state, notice))


def local_delivery(lease: Lease, job: dict) -> tuple:
    """Send one notice at most once. An attempt without a known outcome is looked up and never just sent again."""
    notice, tried = job["input"]["outbox_id"], False
    while True:
        with lease.bound() as connection:
            connection.exec_driver_sql("SELECT FROM runtime.outbox WHERE id = %s FOR UPDATE", (notice,))
            found = connection.exec_driver_sql("""
                SELECT o.state, r.committed_count, d.id AS attempt, d.attempt_key, COALESCE(d.attempt_no, 0) AS sends,
                       COALESCE(o.expires_at <= clock_timestamp(), false)
                       OR o.privacy_generation <> identity.scope_privacy() AS passed
                FROM runtime.outbox AS o CROSS JOIN ingest.receipt AS r LEFT JOIN LATERAL (
                    SELECT id, attempt_key, attempt_no FROM runtime.delivery WHERE outbox_id = o.id
                    ORDER BY attempt_no DESC LIMIT 1
                ) AS d ON true WHERE o.id = %s
            """, (notice,)).one_or_none()
            if found is None:  # The source of the receipt is being deleted.
                raise CannotRun("no_receipt")
            state, attempt, key = found.state, found.attempt, found.attempt_key
            if state == "pending" and found.passed:
                state = "suppressed"
                _move(connection, notice, state)
            elif state == "pending":
                attempt, key = uuid4(), uuid4()
                connection.exec_driver_sql("""
                    INSERT INTO runtime.delivery (id, outbox_id, attempt_no, attempt_key, channel)
                    VALUES (%s, %s, %s, %s, 'local_file')
                """, (attempt, notice, found.sends + 1, key))
                _move(connection, notice, "released")
            elif state == "released":
                _move(connection, notice, "unknown", attempt)
            lease.hold(connection)
        if state not in ("pending", "released", "unknown"):
            return *DONE, json.dumps({"notice": state})

        # The attempt is on record now, so a stop at any point from here on is found by the next run.
        text = f"Your import is done. Rows kept: {found.committed_count}.\n"
        try:
            if state == "pending":
                tried = True
                sent = local_sink.send(key, text)
            else:
                sent = local_sink.look_up(key, text)
        except OSError as error:
            log.error("Job %s could not use the notice folder: %s.", lease.job_id, trace(error))
            if state == "pending":
                continue
            raise TryAgain("sink") from None
        if sent:
            return *DONE, '{"notice": "delivered"}', 0, lambda connection: _move(
                connection, notice, "delivered", attempt)
        if state == "pending":
            continue
        # It is certain now that this attempt was not sent and never will be.
        last = found.sends >= MAX_SENDS
        with lease.bound() as connection:
            _move(connection, notice, "failed" if last else "pending", attempt, "failed")
            lease.hold(connection)
        if last:
            return "failed", "failed", "not_sent"
        if tried:
            raise TryAgain("not_sent")


KINDS = {"import_summary": import_summary, "local_delivery": local_delivery}


def claim(engine) -> Lease | None:
    proof = secrets.token_bytes(32)
    with engine.begin() as connection:
        row = connection.exec_driver_sql("SELECT * FROM runtime.claim_job(%s)", (sha256(proof).digest(),)).one_or_none()
    return row and Lease(engine, row.job_id, row.job_kind, row.token, proof)


def sweep(engine) -> None:
    """Return lost jobs to the queue, remake jobs of a passed authority, close what ended jobs left, make due jobs,
    remove old records and deleted sources.

    One routine that fails does not hold up the others or the queue.
    """
    for routine in ("runtime.recover_jobs()", "runtime.refresh_job()", "runtime.close_notices()",
                    "runtime.dispatch_schedules()", "runtime.clear_old_records()", "privacy.clear_ended_exports()",
                    "identity.clear_old_scopes()"):
        try:
            for _ in range(MAX_REFRESHED):
                with engine.begin() as connection:
                    connection.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
                    more = connection.exec_driver_sql(f"SELECT {routine}").scalar_one()  # nosec B608
                if more is not True:  # Only refresh_job says this. It takes one job for each transaction.
                    break
        except DBAPIError as error:
            log.error("%s failed: %s.", routine, trace(error))
    delete_sources(engine, log)


def work(lease: Lease) -> None:
    """Run a claimed job to its outcome. A renewal runs beside it until the outcome is written."""
    finished = Event()

    def renew():
        while not finished.wait(RENEW_SECONDS):
            try:
                lease.renew()
            except LeaseLost:
                return
            except DBAPIError as error:
                log.warning("Job %s could not renew its lease: %s.", lease.job_id, trace(error))

    job = lease.start()
    renewal = Thread(target=renew, daemon=True)
    renewal.start()
    try:
        try:
            if lease.kind not in KINDS:
                outcome = "failed", "failed", "unknown_kind"
            else:
                outcome = KINDS[lease.kind](lease, job)
        except (DBAPIError, TryAgain) as error:
            log.error("Job %s failed: %s.", lease.job_id, trace(error))
            reason = str(error) if isinstance(error, TryAgain) else "database"
            # Every kind here is safe to repeat: it only reads before its outcome, or records each step first.
            if job["attempts"] < MAX_ATTEMPTS:
                delay = random.uniform(0, 2 ** (job["attempts"] - 1))  # nosec B311
                outcome = "retry_wait", "retry", reason, None, delay
            else:
                outcome = "failed", "failed", reason
        except LeaseLost:
            raise
        except CannotRun as refusal:
            outcome = "failed", "failed", str(refusal)
        except Exception as error:
            log.error("Job %s failed: %s.", lease.job_id, trace(error))
            outcome = "failed", "failed", "program"
        finished.set()
        lease.finish(*outcome)
    finally:
        finished.set()
        renewal.join()
    log.info("Job %s %s: %s.", lease.job_id, lease.kind, outcome[0])


def run_next(engine) -> bool:
    """Run one due job. Say whether there was one."""
    lease = claim(engine)
    if lease is None:
        return False
    try:
        work(lease)
    except LeaseLost:
        log.warning("Job %s lost its lease. Nothing was kept.", lease.job_id)
    return True


@lru_cache(1)
def look_at_backup(hour: str) -> None:
    """Warn at most once in an hour when the newest backup is a day old, or there is none."""
    try:
        made = datetime.fromisoformat(secret_store.load(NEWEST_BACKUP).decode())
    except LookupError:
        made = datetime.min.replace(tzinfo=UTC)
    except Exception as error:  # Windows has an error type of its own. The jobs go on without this.
        log.error("The time of the newest backup cannot be read: %s.", trace(error))
        return
    if datetime.now(UTC) - made > timedelta(hours=24):
        log.warning("There is no backup of the last 24 hours. Make one with: python -B -m app.backup make FOLDER")


def run(engine, stop: Event) -> None:
    """Work until told to stop. A job that has started is finished first."""
    # ponytail: one runner does one job at a time, so a sweep and a lost job wait for the job that is running. The two
    # minutes for a lost job hold while jobs take less than about 80 seconds. Then start a second runner.
    due = monotonic()
    while not stop.is_set():
        look_at_backup(f"{datetime.now(UTC):%Y%m%d%H}")
        try:
            if monotonic() >= due:
                due = monotonic() + SWEEP_SECONDS
                sweep(engine)
            if not stop.is_set() and run_next(engine):
                continue
        except DBAPIError as error:
            log.error("The runner cannot reach its records: %s.", trace(error))
        stop.wait(LOOK_SECONDS)


def main() -> None:
    show()
    stop = Event()
    for name in ("SIGINT", "SIGTERM", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), lambda *_: stop.set())
    keep(log, "runner")
    try:
        run(create_database_engine(WORKER_ROLE), stop)
    except Exception as error:
        log.error("The runner stopped: %s.", trace(error))
        raise SystemExit(1) from None  # Python would print the text of the error.


if __name__ == "__main__":
    main()
