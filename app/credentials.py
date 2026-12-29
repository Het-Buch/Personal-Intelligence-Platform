"""Check login names, passwords, authenticator codes and recovery codes for local sign-in."""

from base64 import b32encode
from functools import cache
from hashlib import sha256
import hmac
from io import StringIO
import logging
from pathlib import Path
import re
import secrets
from threading import Lock
from unicodedata import normalize
from urllib.parse import quote

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
import segno


log = logging.getLogger("uvicorn.error")
RECOVERY_MARKS = "23456789BCDFGHJKMNPQRSTVWXYZ"
ISSUER = "Personal Intelligence Platform"
COMMON_PASSWORDS = Path(__file__).with_name("common_passwords.txt")

# About 0.4 seconds a check on the owner's laptop.
_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=1)
_DECOY = _hasher.hash(secrets.token_hex())
# The exact text, because the library's own reader accepts looser forms.
_APPROVED = re.compile(re.escape(_DECOY.rsplit("$", 2)[0]) + "[$][A-Za-z0-9+/]{21}[AQgw][$][A-Za-z0-9+/]{42}[AEIMQUYcgkosw048]")
# ponytail: one check at a time holds memory to 64 MiB. Raise it when people wait to sign in.
_one_check = Lock()


def login_name(address: str) -> str:
    """Return one spelling for each mailbox. Refuse aliases and every other mail service.

    This shows neither that the mailbox is approved nor that the person controls it.
    An invitation must keep the exact address, because Gmail spellings share one name here.
    """
    name, _, domain = address.rpartition("@")
    if len(name) > 64 or not re.fullmatch(r"[A-Za-z0-9]+(\.[A-Za-z0-9]+)*", name) or domain.lower() != "gmail.com":
        raise ValueError("Use a plain Gmail address, not an alias.")
    return name.replace(".", "").lower() + "@gmail.com"


def _usable(password: str) -> str | None:
    """Apply one length rule to the normalised text, so every spelling gets the same answer.

    The first limit bounds the work. A normalised character has at most four parts.
    """
    if len(password) > 4 * 1024:
        return None
    try:
        password.encode()
    except UnicodeEncodeError:
        return None
    password = normalize("NFC", password)
    return password if 15 <= len(password) <= 1024 else None


@cache
def _common_passwords() -> frozenset[str]:
    return frozenset(COMMON_PASSWORDS.read_text(encoding="ascii").splitlines())


def hash_password(password: str) -> str:
    """Refuse a common password in any mix of capitals, then hash the password as typed."""
    password = _usable(password)
    if password is None:
        raise ValueError("Use a password of 15 to 1,024 ordinary characters.")
    if sha256(password.casefold().encode()).hexdigest()[:16] in _common_passwords():
        raise ValueError("This is on a public list of common passwords. Choose another one.")
    with _one_check:
        return _hasher.hash(password)


def verify_password(stored: str | None, password: str) -> bool:
    """Do the same work for an unknown account, so the time taken does not reveal it.

    A damaged stored hash, or one with another type or cost, never runs.
    A failure inside argon2, such as too little memory, raises its VerificationError.
    """
    password = _usable(password)
    if password is None:
        return False
    if stored is not None and not _APPROVED.fullmatch(stored):
        log.error("A stored password hash has an unapproved form or cost.")
        stored = None
    try:
        with _one_check:
            _hasher.verify(stored or _DECOY, password)
    except VerifyMismatchError:
        return False
    return stored is not None


def authenticator_address(login: str, secret: bytes) -> str:
    """Return the text of the setup QR. It contains the secret, so never log or store it."""
    issuer = quote(ISSUER)
    return f"otpauth://totp/{issuer}:{quote(login)}?secret={b32encode(secret).decode()}&issuer={issuer}"


def qr_drawing(text: str) -> str:
    """Draw a QR for a terminal in white on black, whatever colours the terminal uses."""
    drawing = StringIO()
    segno.make(text, micro=False).terminal(drawing, border=4, compact=True)
    return "\n".join(f"\x1b[97;40m{line}\x1b[0m" for line in drawing.getvalue().splitlines())


def _authenticator_code(secret: bytes, step: int) -> str:
    digest = hmac.digest(secret, step.to_bytes(8, signed=True), "sha1")
    start = digest[-1] & 15
    return f"{(int.from_bytes(digest[start:start + 4]) & 0x7FFFFFFF) % 1_000_000:06}"


def proved_step(secret: bytes, code: str, now: float) -> int | None:
    """Return the current or previous 30-second step proved by the code.

    The caller must store the step and refuse any step at or below the last one.
    """
    if not re.fullmatch("[0-9]{6}", code):
        return None
    current = int(now) // 30
    for step in (current, current - 1):
        if hmac.compare_digest(_authenticator_code(secret, step), code):
            return step
    return None


def new_recovery_codes() -> list[str]:
    """Make ten codes of about 72 random bits each. Store only their password hashes."""
    return [
        "-".join("".join(secrets.choice(RECOVERY_MARKS) for _ in range(5)) for _ in range(3))
        for _ in range(10)
    ]


def plain_recovery_code(typed: str) -> str:
    return re.sub("[^0-9A-Z]", "", typed.upper())
