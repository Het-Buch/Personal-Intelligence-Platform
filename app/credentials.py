"""Check login names, passwords, authenticator codes and recovery codes for local sign-in."""

import hmac
import re
import secrets
from threading import Lock
from unicodedata import normalize

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError


MAIL_DOMAINS = frozenset({"gmail.com", "outlook.com", "yahoo.com", "rediffmail.com"})
MIN_PASSWORD_LENGTH = 15
RECOVERY_MARKS = "23456789BCDFGHJKMNPQRSTVWXYZ"

# About 0.4 seconds a check on the owner's laptop.
_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=1)
_DECOY = _hasher.hash(secrets.token_hex())
# ponytail: one check at a time holds memory to 64 MiB. Raise it when people wait to sign in.
_one_check = Lock()


def login_name(address: str) -> str:
    """Return one spelling for each mailbox. Refuse aliases and unlisted mail services.

    This shows neither that the mailbox is approved nor that the person controls it.
    """
    match = re.fullmatch(r"([A-Za-z0-9]+(?:[._][A-Za-z0-9]+)*)@([A-Za-z.]+)", address)
    if not match or len(match[1]) > 64 or match[2].lower() not in MAIL_DOMAINS:
        raise ValueError(
            "Use a plain address from " + ", ".join(sorted(MAIL_DOMAINS)) + ", with no plus or hyphen."
        )
    name, domain = match[1].lower(), match[2].lower()
    if domain == "gmail.com":
        name = name.replace(".", "")
    return f"{name}@{domain}"


def hash_password(password: str) -> str:
    password = normalize("NFC", password)
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Use a password of at least {MIN_PASSWORD_LENGTH} characters.")
    with _one_check:
        return _hasher.hash(password)


def verify_password(stored: str | None, password: str) -> bool:
    """Do the same work for an unknown account, so the time taken does not reveal it."""
    with _one_check:
        try:
            _hasher.verify(stored or _DECOY, normalize("NFC", password))
        except VerifyMismatchError:
            return False
    return stored is not None


def _authenticator_code(secret: bytes, step: int) -> str:
    digest = hmac.digest(secret, step.to_bytes(8, signed=True), "sha1")
    start = digest[-1] & 15
    return f"{(int.from_bytes(digest[start:start + 4]) & 0x7FFFFFFF) % 1_000_000:06}"


def proved_step(secret: bytes, code: str, now: float) -> int | None:
    """Return the current or previous 30-second step proved by the code.

    The caller must store the step and refuse any step at or below the last one.
    """
    current = int(now) // 30
    for step in (current, current - 1):
        if hmac.compare_digest(_authenticator_code(secret, step).encode(), code.encode()):
            return step
    return None


def new_recovery_codes() -> list[str]:
    """Make ten codes of about 72 random bits each. Store only their password hashes."""
    return [
        "-".join("".join(secrets.choice(RECOVERY_MARKS) for _ in range(5)) for _ in range(3))
        for _ in range(10)
    ]


def plain_recovery_code(typed: str) -> str:
    return typed.upper().replace("-", "").replace(" ", "")
