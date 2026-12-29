"""Check login names, passwords, authenticator codes and recovery codes for local sign-in."""

import hmac
import logging
import re
import secrets
from threading import Lock
from unicodedata import normalize

from argon2 import PasswordHasher, extract_parameters
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError


log = logging.getLogger("uvicorn.error")
MAIL_DOMAINS = frozenset({"gmail.com", "outlook.com", "yahoo.com", "rediffmail.com"})
RECOVERY_MARKS = "23456789BCDFGHJKMNPQRSTVWXYZ"

# About 0.4 seconds a check on the owner's laptop.
_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=1)
_DECOY = _hasher.hash(secrets.token_hex())
_APPROVED = extract_parameters(_DECOY)
# ponytail: one check at a time holds memory to 64 MiB. Raise it when people wait to sign in.
_one_check = Lock()


def login_name(address: str) -> str:
    """Return one spelling for each mailbox. Refuse aliases and unlisted mail services.

    This shows neither that the mailbox is approved nor that the person controls it.
    An invitation must keep the exact address, because Gmail spellings share one name here.
    """
    match = len(address) <= 254 and re.fullmatch(
        r"([A-Za-z0-9]+(?:[._-][A-Za-z0-9]+)*)@([A-Za-z.]+)", address
    )
    name, domain = (match[1].lower(), match[2].lower()) if match else ("", "")
    # Yahoo's disposable addresses are a base name, a hyphen and a keyword.
    if domain not in MAIL_DOMAINS or len(name) > 64 or (domain == "yahoo.com" and "-" in name):
        raise ValueError("Use a plain address, not an alias, from " + ", ".join(sorted(MAIL_DOMAINS)) + ".")
    if domain == "gmail.com":
        name = name.replace(".", "")
    return f"{name}@{domain}"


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


def _approved(stored: str) -> bool:
    try:
        return extract_parameters(stored) == _APPROVED
    except InvalidHashError:
        return False


def hash_password(password: str) -> str:
    password = _usable(password)
    if password is None:
        raise ValueError("Use a password of 15 to 1,024 ordinary characters.")
    with _one_check:
        return _hasher.hash(password)


def verify_password(stored: str | None, password: str) -> bool:
    """Do the same work for an unknown account, so the time taken does not reveal it.

    A stored hash with another type or cost never runs, so it cannot raise the memory used.
    """
    password = _usable(password)
    if password is None:
        return False
    if stored is not None and not _approved(stored):
        log.error("A stored password hash has an unapproved form or cost.")
        stored = None
    try:
        with _one_check:
            _hasher.verify(stored or _DECOY, password)
    except VerifyMismatchError:
        return False
    except VerificationError:
        log.error("A stored password hash is damaged.")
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
