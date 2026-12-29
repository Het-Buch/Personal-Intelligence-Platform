"""Create the first owner from a terminal on this laptop. No network route leads here."""

from getpass import getpass
from hashlib import sha256
import hmac
import secrets
import sys
import time
from uuid import uuid4

from colorama import just_fix_windows_console
from sqlalchemy.exc import DBAPIError

from app import credentials, secret_store
from app.database import DatabasePolicyError, SETUP_ROLE, create_database_engine


SETUP_SECRET = "setup/secret"
LIMIT_KEY = "sign-in/limit-key"
SETUP_SECONDS = 15 * 60
QR_SECONDS = 5 * 60
CLEAR = "\x1b[2J\x1b[3J\x1b[H"


class SetupRefused(Exception):
    """Setup stops. The message is safe to show."""


def new_setup_secret(now: float) -> str:
    """Replace the earlier secret. Windows keeps only the digest and the expiry."""
    text = credentials.new_recovery_codes()[0]
    digest = sha256(credentials.plain_recovery_code(text).encode()).digest()
    secret_store.save(SETUP_SECRET, int(now + SETUP_SECONDS).to_bytes(8) + digest)
    return text


def _setup_secret_matches(typed: str, now: float) -> bool:
    try:
        stored = secret_store.load(SETUP_SECRET)
    except LookupError:
        return False
    digest = sha256(credentials.plain_recovery_code(typed).encode()).digest()
    return hmac.compare_digest(stored[8:], digest) and now < int.from_bytes(stored[:8])


def _call(engine, routine: str, *values):
    """Run one routine in its own committed transaction."""
    with engine.begin() as connection:
        marks = ", ".join(["%s"] * len(values))
        return connection.exec_driver_sql(f"SELECT identity.{routine}({marks})", values).scalar_one()


def _reserve(engine, login: str):
    """Count this attempt before its proof is checked. The caller clears it after a success."""
    try:
        key = secret_store.load(LIMIT_KEY)
    except LookupError:
        key = secrets.token_bytes(32)
        secret_store.save(LIMIT_KEY, key)
    login_key, source_key = (
        hmac.digest(key, text.encode(), "sha256") for text in (f"login:{login}", "source:local setup")
    )
    attempt = _call(engine, "reserve_attempt", login_key, source_key)
    if attempt is None:
        raise SetupRefused("Too many wrong tries. Wait 15 minutes, then start again.")
    return attempt


def _choose_password(ask_hidden, show) -> str:
    while True:
        password = ask_hidden("Password, at least 15 characters: ")
        if password != ask_hidden("The same password again: "):
            show("The two passwords differ. Try again.")
            continue
        try:
            return credentials.hash_password(password)
        except ValueError as problem:
            show(str(problem))


def _prove_authenticator(engine, login, ask, show, clock):
    """Show a fresh QR until one of its codes is right. Return the secret, the step and the attempt."""
    while True:
        secret = secrets.token_bytes(20)
        expires = clock() + QR_SECONDS
        show(CLEAR + credentials.qr_drawing(credentials.authenticator_address(login, secret)))
        show("Scan this with your authenticator app. It works for 5 minutes.")
        while True:
            code = ask("6-digit code, or N for a new QR: ").strip()
            if clock() >= expires:
                show("That QR has expired. Here is a new one.")
                break
            if code.upper() == "N":
                break
            attempt = _reserve(engine, login)
            step = credentials.proved_step(secret, code, clock())
            if step is not None:
                return secret, step, attempt
            show("That code is not right. Wait for the next one and try again.")


def enrol(engine, ask, ask_hidden, show, clock=time.time) -> None:
    if not _call(engine, "setup_is_open"):
        raise SetupRefused("Setup is closed. An owner already exists.")
    try:
        login = credentials.login_name(ask("Gmail address: ").strip())
    except ValueError as problem:
        raise SetupRefused(str(problem)) from None
    if ask(f"Can you open the inbox of {login} now? Type yes: ").strip().lower() != "yes":
        raise SetupRefused("Setup needs an inbox that you control.")
    attempt = _reserve(engine, login)
    if not _setup_secret_matches(ask_hidden("Setup secret: "), clock()):
        raise SetupRefused("The setup secret is wrong or has expired.")
    _call(engine, "clear_attempt", attempt)

    password_hash = _choose_password(ask_hidden, show)
    show("Preparing your recovery codes. This takes a few seconds.")
    codes = credentials.new_recovery_codes()
    code_hashes = [credentials.hash_password(credentials.plain_recovery_code(code)) for code in codes]

    secret, step, attempt = _prove_authenticator(engine, login, ask, show, clock)
    reference = uuid4()
    name = f"authenticator/{reference}"
    # Windows gets the secret first. An owner whose secret is missing could never sign in.
    secret_store.save(name, secret)
    try:
        _call(engine, "create_first_owner", login, password_hash, reference, step, code_hashes)
    except BaseException as error:
        # A refusal rolled everything back. A lost connection (class 08 or 57, or no code) can hide a commit.
        state = getattr(getattr(error, "orig", None), "sqlstate", None)
        if (state and state[:2] not in ("08", "57")) or _call(engine, "setup_is_open"):
            secret_store.remove(name)
        raise
    show(CLEAR + "Your account is ready. Write down these recovery codes. They are shown only once.\n")
    show("\n".join(codes))
    ask("\nPress Enter when you have saved them. The screen will be cleared.")
    show(CLEAR + "Setup is finished.")
    secret_store.remove(SETUP_SECRET)
    _call(engine, "clear_attempt", attempt)


def main() -> int:
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        print("Run setup in your own terminal window.", file=sys.stderr)
        return 1
    just_fix_windows_console()  # Without it a plain console window prints CLEAR and leaves the codes on screen.
    if sys.argv[1:] == ["secret"]:
        print(f"Setup secret, for the next 15 minutes: {new_setup_secret(time.time())}")
        return 0
    if sys.argv[1:]:
        print("Use: python -m app.setup secret, then python -m app.setup", file=sys.stderr)
        return 1
    try:
        enrol(create_database_engine(SETUP_ROLE), input, getpass, print)
    except (SetupRefused, DatabasePolicyError) as refusal:
        print(refusal, file=sys.stderr)
        return 1
    except DBAPIError as error:
        print(f"The database stopped setup ({getattr(error.orig, 'sqlstate', None)}).", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
