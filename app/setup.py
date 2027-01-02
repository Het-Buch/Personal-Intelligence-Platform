"""Create the first owner, replace a lost authenticator, or disable an account.

This runs in a terminal on this laptop. No network route leads here.
"""

from datetime import UTC, datetime
from getpass import getpass
import secrets
import sys
import time
from uuid import uuid4

from colorama import just_fix_windows_console
from sqlalchemy.exc import DBAPIError

from app import credentials, journal, secret_store
from app.database import DatabasePolicyError, SETUP_ROLE, create_database_engine
from app.identity_store import call as _call, call_row, clock_is_sound, reserve


QR_SECONDS = 5 * 60
CLEAR = "\x1b[2J\x1b[3J\x1b[H"
CLOSED = "Setup is closed. An owner already exists."
UNKNOWN = ("The database does not answer, so the result is unknown. When it is back, try to sign in with the new "
           "authenticator. If that works, use the codes below. If not, start again, with an earlier code if you "
           "have one.")


class SetupRefused(Exception):
    """Setup stops. The message is safe to show."""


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
    attempt = reserve(engine, login, "local setup")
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


def _prove_authenticator(engine, login, ask, show, clock, until=None):
    """Show a fresh QR until one of its codes is right. Return the secret, its deadline, the step and the attempt.

    Without a fixed deadline each QR gets its own five minutes.
    """
    notice = "Scan this with your authenticator app."
    while True:
        secret = secrets.token_bytes(20)
        expires = until or clock() + QR_SECONDS
        show(CLEAR + credentials.qr_drawing(credentials.authenticator_address(login, secret)))
        show(f"{notice} It works until {time.strftime('%H:%M:%S', time.localtime(expires))}.")
        while True:
            code = ask("6-digit code, or N for a new QR: ").strip()
            if code.upper() == "N":
                break
            attempt = _reserve(engine, login)
            now = clock()  # Counting the try can wait, so read the time after it.
            if now >= expires:
                _call(engine, "clear_attempt", attempt)
                if until:
                    raise SetupRefused("The time is over and nothing has changed. Start again with the same codes.")
                notice = "That QR has expired. Scan this new one."
                break
            step = credentials.proved_step(secret, code, now)
            if step is not None:
                return secret, expires, step, attempt
            show("That code is not right. Wait for the next one and try again. If it keeps failing, "
                 "check the clock of this computer.")


def _check_clock(engine, clock) -> None:
    if not clock_is_sound(engine, clock):
        raise SetupRefused("The clock of this computer looks wrong. Set the right time, then start again.")


def _ask_address(ask) -> tuple[str, str]:
    """Return the address as typed and its login name."""
    address = ask("Gmail address: ").strip()
    try:
        return address, credentials.login_name(address)
    except ValueError as problem:
        raise SetupRefused(str(problem)) from None


def _new_codes(show) -> tuple[list[str], list[str]]:
    show("Preparing your recovery codes. This takes a few seconds.")
    codes = credentials.new_recovery_codes()
    return codes, [credentials.hash_password(credentials.plain_recovery_code(code)) for code in codes]


def _activate(engine, codes, ask, show, secret: bytes, routine: str, *before, step: int, after) -> None:
    """Start using the new authenticator, then show the recovery codes once."""
    reference, notice = uuid4(), "Your account is ready."
    name = f"authenticator/{reference}"
    # Windows gets the secret first. An account whose secret is missing could never sign in.
    secret_store.save(name, secret)
    try:
        _call(engine, routine, *before, reference, step, *after)
    except BaseException:
        try:
            linked = _call(engine, "secret_is_linked", reference)
        except (DBAPIError, DatabasePolicyError):
            notice = UNKNOWN
        else:
            if not linked:
                secret_store.remove(name)
                raise
    show(f"{CLEAR}{notice} Write down these recovery codes. They are shown only once.\n")
    show("\n".join(codes))
    ask("\nPress Enter when you have saved them. The screen will be cleared.")
    if notice is UNKNOWN:
        show(CLEAR)
        raise SetupRefused("The result is unknown. Try to sign in when the database is back.")


def enrol(engine, ask, ask_hidden, show, clock=time.time) -> None:
    if not _call(engine, "setup_is_open"):
        raise SetupRefused(CLOSED)
    _check_clock(engine, clock)
    address, login = _ask_address(ask)
    if ask(f"Have you opened the inbox of {address}, and is it the owner's? Type yes: ").strip().lower() != "yes":
        raise SetupRefused("Setup needs an inbox that you control.")
    attempt = _reserve(engine, login)
    proof = _proof(ask_hidden("Setup secret: "))
    if not _call(engine, "setup_is_approved", proof):
        raise SetupRefused("The setup secret is wrong or has expired.")
    _call(engine, "clear_attempt", attempt)
    try:
        journal.start(lambda wanted: _call(engine, "start_journal", wanted))
    except (journal.JournalError, OSError) as problem:
        raise SetupRefused(f"The journal of deletions cannot begin. {problem}") from None

    password_hash = _choose_password(ask_hidden, show)
    codes, code_hashes = _new_codes(show)
    secret, expires, step, attempt = _prove_authenticator(engine, login, ask, show, clock)
    _activate(engine, codes, ask, show, secret, "create_first_owner", proof, login, password_hash, step=step,
              after=(code_hashes, datetime.fromtimestamp(expires, UTC)))
    show(CLEAR + "Setup is finished.")
    _call(engine, "clear_attempt", attempt)


def recover(engine, ask, ask_hidden, show, clock=time.time) -> None:
    """Replace a lost authenticator. The earlier one works until a code from the new one is right."""
    _check_clock(engine, clock)
    _, login = _ask_address(ask)
    attempt = _reserve(engine, login)
    password = ask_hidden("Password: ")
    typed = credentials.plain_recovery_code(ask_hidden("One of your recovery codes: "))
    account = call_row(engine, "recovery_account", login)
    used = None
    if credentials.verify_password(account and account.password_hash, password):
        used = next((one for one, stored in zip(account.code_ids, account.code_hashes)
                     if credentials.verify_password(stored, typed)), None)
    if used is None:
        raise SetupRefused("These details are not right.")
    codes, code_hashes = _new_codes(show)
    challenge = secrets.token_bytes(32)
    deadline = _call(engine, "open_recovery", account.account_id, account.generation, attempt, challenge)
    secret, _, step, attempt = _prove_authenticator(engine, login, ask, show, clock, deadline.timestamp())
    _activate(engine, codes, ask, show, secret, "finish_recovery", challenge, used, attempt, step=step,
              after=(code_hashes,))
    show(CLEAR + "The new authenticator is ready and every session has ended. Delete the old entry in your app.")
    secret_store.remove(f"authenticator/{account.secret_ref}")


def set_state(engine, wanted: str, ask, show) -> None:
    _, login = _ask_address(ask)
    effect = {
        "disabled": "This ends every session, stops all automatic work and refuses new sign-ins",
        "active": "This allows sign-in again and leaves automatic work stopped",
    }[wanted]
    if ask(f"{effect} for {login}. Type yes: ").strip().lower() != "yes":
        raise SetupRefused("Nothing has changed.")
    if not _call(engine, "set_account_state", login, wanted):
        raise SetupRefused(f"This account is already {wanted}, or it does not exist.")
    show(f"The account is {wanted}.")


def main() -> int:
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        print("Run setup in your own terminal window.", file=sys.stderr)
        return 1
    just_fix_windows_console()  # Without it a plain console window prints CLEAR and leaves the codes on screen.
    commands = {
        "": lambda engine: enrol(engine, input, getpass, print),
        "secret": lambda engine: print(f"Setup secret, for the next 15 minutes: {new_setup_secret(engine)}"),
        "recover": lambda engine: recover(engine, input, getpass, print),
        "disable": lambda engine: set_state(engine, "disabled", input, print),
        "enable": lambda engine: set_state(engine, "active", input, print),
    }
    chosen = commands.get(" ".join(sys.argv[1:]))
    if chosen is None:
        print("Use: python -m app.setup secret, then python -m app.setup. For an account that exists: "
              "python -m app.setup recover, disable or enable.", file=sys.stderr)
        return 1
    try:
        chosen(create_database_engine(SETUP_ROLE))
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
