"""Carry out the deletions that owners asked for, one safe step at a time. Only the runner does this."""

import logging
import os
from time import monotonic

from sqlalchemy.exc import DBAPIError

from app import journal, local_sink
from app.error_log import trace


PURGE_ROWS = 10_000
PURGE_SECONDS = 10  # In one sweep, so that the queue is not held up. The rest waits for the next one.


def recipient() -> str | None:
    """Return the public key of the owner. Without one, no deletion is taken."""
    key = os.environ.get("PIP_BACKUP_RECIPIENT", "")
    return key if journal.RECIPIENT.fullmatch(key) else None


def _step(engine, routine: str, *values):
    with engine.begin() as connection:
        connection.exec_driver_sql("SET LOCAL lock_timeout = '5s'")
        marks = ", ".join(["%s"] * len(values))
        return connection.exec_driver_sql(f"SELECT * FROM privacy.{routine}({marks})", values).one()  # nosec B608


def _record(engine, request) -> bool:
    """Put the deletion into the journal. False means that an earlier one has to come first."""
    with engine.begin() as connection:
        made = connection.exec_driver_sql("SELECT * FROM privacy.number_entry(%s)", (request,)).one()
        if made.number is None:
            return False
        entry = journal.entry(made.journal, made.number, request, made.owner, made.workspace, made.target, made.cutoff,
                              made.prior)
        connection.exec_driver_sql("SELECT privacy.keep_digest(%s, %s)", (request, journal.digest(entry)))
    journal.add(entry, recipient() or "")
    journal.copy_out(journal.COPY, journal.latest())
    _step(engine, "set_recorded", request)
    return True


def delete_sources(engine, log: logging.Logger) -> None:
    """Go on with every open deletion. One that fails waits for the next sweep and holds up nothing else."""
    until = monotonic() + PURGE_SECONDS
    try:
        with engine.begin() as connection:
            waiting = connection.exec_driver_sql("SELECT * FROM privacy.waiting_deletions()").all()
    except DBAPIError as error:
        log.error("The open deletions cannot be read: %s.", trace(error))
        return
    for request, recorded in waiting:
        try:
            if not recorded:
                # No job of the source runs after this, and no late worker can write one of these notices again.
                for key in _step(engine, "cancel_source", request)[0]:
                    local_sink.erase(key)
                if not _record(engine, request):
                    continue
            while _step(engine, "purge_source", request, PURGE_ROWS)[0] and monotonic() < until:
                pass
        except Exception as error:  # Windows has an error type of its own for the checkpoint.
            log.error("Deletion %s waits: %s.", request, trace(error))
