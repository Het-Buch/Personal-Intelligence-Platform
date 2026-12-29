"""Create the first owner from a terminal on this laptop. No network route leads here."""

from datetime import UTC, datetime
from getpass import getpass
import hmac
import secrets
import sys
import time
from uuid import uuid4

from colorama import just_fix_windows_console
from sqlalchemy.exc import DBAPIError

from app import credentials, secret_store
from app.database import DatabasePolicyError, SETUP_ROLE, create_database_engine


LIMIT_KEY = "sign-in/limit-key"
QR_SECONDS = 5 * 60
CLEAR = "\x1b[2J\x1b[3J\x1b[H"
CLOSED = "Setup is closed. An owner already exists."


class SetupRefused(Exception):
    """Setup stops. The message is safe to show."""


def _call(engine, routine: str, *values):
    """Run one routine in its own committed transaction."""
    with engine.begin() as connection:
        marks = ", ".join(["%s"] * len(values))
        return connection.exec_driver_sql(f"SELECT identity.{routine}({marks})", values).scalar_one()


def _proof(setup_secret: str) -> bytes:
    return credentials.plain_recovery_code(setup_secret).encode()


def new_setup_secret(engine) -> str:
    """Replace the earlier secret. The database keeps only its hash, for 15 minutes."""
    secret = credentials.new_recovery_codes()[0]
    if not _call(engine, "open_setup", _proof(secret)):
        raise SetupRefused(CLOSED)
    return secret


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
    """Show a fresh QR until one of its codes is right. Return the secret, its deadline, the step and the attempt."""
    notice = "Scan this with your authenticator app."
    while True:
        secret = secrets.token_bytes(20)
        expires = clock() + QR_SECONDS
        show(CLEAR + credentials.qr_drawing(credentials.authenticator_address(login, secret)))
        show(notice + " It works for 5 minutes.")
        while True:
            code = ask("6-digit code, or N for a new QR: ").strip()
            if code.upper() == "N":
                break
            attempt = _reserve(engine, login)
            now = clock()  # Counting the try can wait, so read the time after it.
            if now >= expires:
                _call(engine, "clear_attempt", attempt)
                notice = "That QR has expired. Scan this new one."
                break
            step = credentials.proved_step(secret, code, now)
            if step is not None:
                return secret, expires, step, attempt
            show("That code is not right. Wait for the next one and try again.")


def _was_created(engine, reference, error) -> bool:
    """Ask how a failed activation ended. An answer of no means that its secret is not in use."""
    try:
        return _call(engine, "secret_is_linked", reference)
    except (DBAPIError, DatabasePolicyError):
        raise SetupRefused(
            "The database does not answer, so the result is unknown. Run setup again when it is back. "
            "If setup is closed, your account exists without recovery codes."
        ) from error


def enrol(engine, ask, ask_hidden, show, clock=time.time) -> None:
    if not _call(engine, "setup_is_open"):
        raise SetupRefused(CLOSED)
    try:
        address = ask("Gmail address: ").strip()
        login = credentials.login_name(address)
    except ValueError as problem:
        raise SetupRefused(str(problem)) from None
    if ask(f"Have you opened the inbox of {address}, and is it the owner's? Type yes: ").strip().lower() != "yes":
        raise SetupRefused("Setup needs an inbox that you control.")
    attempt = _reserve(engine, login)
    proof = _proof(ask_hidden("Setup secret: "))
    if not _call(engine, "setup_is_approved", proof):
        raise SetupRefused("The setup secret is wrong or has expired.")
    _call(engine, "clear_attempt", attempt)

    password_hash = _choose_password(ask_hidden, show)
    show("Preparing your recovery codes. This takes a few seconds.")
    codes = credentials.new_recovery_codes()
    code_hashes = [credentials.hash_password(credentials.plain_recovery_code(code)) for code in codes]

    secret, expires, step, attempt = _prove_authenticator(engine, login, ask, show, clock)
    reference = uuid4()
    name = f"authenticator/{reference}"
    # Windows gets the secret first. An owner whose secret is missing could never sign in.
    secret_store.save(name, secret)
    try:
        _call(engine, "create_first_owner", proof, login, password_hash, reference, step, code_hashes,
              datetime.fromtimestamp(expires, UTC))
    except BaseException as error:
        if not _was_created(engine, reference, error):
            secret_store.remove(name)
            raise
    show(CLEAR + "Your account is ready. Write down these recovery codes. They are shown only once.\n")
    show("\n".join(codes))
    ask("\nPress Enter when you have saved them. The screen will be cleared.")
    show(CLEAR + "Setup is finished.")
    _call(engine, "clear_attempt", attempt)


def main() -> int:
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        print("Run setup in your own terminal window.", file=sys.stderr)
        return 1
    just_fix_windows_console()  # Without it a plain console window prints CLEAR and leaves the codes on screen.
    if sys.argv[1:] not in ([], ["secret"]):
        print("Use: python -m app.setup secret, then python -m app.setup", file=sys.stderr)
        return 1
    try:
        engine = create_database_engine(SETUP_ROLE)
        if sys.argv[1:]:
            print(f"Setup secret, for the next 15 minutes: {new_setup_secret(engine)}")
        else:
            enrol(engine, input, getpass, print)
    except (SetupRefused, DatabasePolicyError) as refusal:
        print(refusal, file=sys.stderr)
        return 1
    except DBAPIError as error:
        # These two codes carry only the fixed messages of the setup routine.
        state = getattr(error.orig, "sqlstate", None)
        reason = error.orig.diag.message_primary if state in ("28000", "55000") else state or "no database connection"
        print(f"The database stopped setup: {reason}. Start again.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
