"""Keep secrets in Windows Credential Manager. The database holds only their references."""

from base64 import b64decode, b64encode

from win32ctypes.pywin32 import pywintypes, win32cred


PREFIX = "Personal Intelligence Platform"
NOT_FOUND = 1168


def save(name: str, secret: bytes) -> None:
    """Add or replace a secret for this Windows user on this computer only."""
    win32cred.CredWrite({
        "Type": win32cred.CRED_TYPE_GENERIC,
        "TargetName": f"{PREFIX}/{name}",
        "UserName": "",
        "CredentialBlob": b64encode(secret).decode(),
        "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE,
    })


def load(name: str) -> bytes:
    try:
        stored = win32cred.CredRead(f"{PREFIX}/{name}", win32cred.CRED_TYPE_GENERIC)
    except pywintypes.error as error:
        if error.winerror != NOT_FOUND:
            raise
        raise LookupError("A stored secret is missing.") from None
    return b64decode(stored["CredentialBlob"].decode("utf-16-le"), validate=True)


def remove(name: str) -> None:
    try:
        win32cred.CredDelete(f"{PREFIX}/{name}", win32cred.CRED_TYPE_GENERIC)
    except pywintypes.error as error:
        if error.winerror != NOT_FOUND:
            raise
