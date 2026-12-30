"""Call the restricted identity routines. Setup and sign-in share one count of failed tries."""

import hmac
import secrets
import time

from app import secret_store


LIMIT_KEY = "sign-in/limit-key"
CLOCK_SLACK = 5


def call_row(engine, routine: str, *values):
    """Run one routine in its own committed transaction. Return its row, or None without one."""
    with engine.begin() as connection:
        marks = ", ".join(["%s"] * len(values))
        # Each caller names a fixed routine. The values are bound.
        statement = f"SELECT * FROM identity.{routine}({marks})"  # nosec B608
        return connection.exec_driver_sql(statement, values).one_or_none()


def call(engine, routine: str, *values):
    """Run a routine that returns one value."""
    row = call_row(engine, routine, *values)
    return row and row[0]


def reserve(engine, login: str, source: str):
    """Count this try before its proof is checked. Return None when the login or the source has no try left."""
    try:
        key = secret_store.load(LIMIT_KEY)
    except LookupError:
        key = secrets.token_bytes(32)
        secret_store.save(LIMIT_KEY, key)
    login_key, source_key = (
        hmac.digest(key, text.encode(), "sha256") for text in (f"login:{login}", f"source:{source}")
    )
    return call(engine, "reserve_attempt", login_key, source_key)


def clock_is_sound(engine, clock=time.time) -> bool:
    """Compare this clock with the database's. The database gives none if it is behind the last proved code."""
    before = clock()
    reading = call(engine, "sound_clock")
    return reading is not None and before - CLOCK_SLACK <= reading.timestamp() <= clock() + CLOCK_SLACK
