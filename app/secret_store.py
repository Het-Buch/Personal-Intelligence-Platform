"""Keep secrets in Windows Credential Manager, and ask Windows who may open a file.

The database holds only the references of the secrets.
"""

from base64 import b64decode, b64encode
from contextlib import contextmanager
import ctypes
from pathlib import Path
import re

from win32ctypes.pywin32 import pywintypes, win32cred


PREFIX = "Personal Intelligence Platform"
NOT_FOUND = 1168
FILE, PROCESS = 1, 6  # Kinds of objects that have an owner and rights.
OWNER_AND_RIGHTS = 1 | 4
# The system, administrators, the owner of the file and whoever makes a file in the folder.
TRUSTED = {"SY", "BA", "OW", "CO"}
_windows = ctypes.WinDLL("advapi32", use_last_error=True)
_kernel = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
_kernel.CreateMutexW.restype = ctypes.c_void_p
_kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
_kernel.WaitForSingleObject.restype = ctypes.c_ulong
_kernel.ReleaseMutex.argtypes = _kernel.CloseHandle.argtypes = [ctypes.c_void_p]
TAKEN, LEFT_BY_A_DEAD_PROGRAM = 0, 0x80
_free = _kernel.LocalFree
_free.argtypes, _free.restype = [ctypes.c_void_p], ctypes.c_void_p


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


@contextmanager
def alone(name: str, seconds: float = 10):
    """Let one program or thread at a time change this stored secret and what belongs to it.

    The lock has the name of the secret, so no setting for a folder can lead to another lock. Windows ends it when a
    program dies. The thread that has it may take it again.
    """
    held = _kernel.CreateMutexW(None, False, f"Global\\{PREFIX}/{name}")
    if not held:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if _kernel.WaitForSingleObject(held, int(seconds * 1000)) not in (TAKEN, LEFT_BY_A_DEAD_PROGRAM):
            raise TimeoutError("Another program is busy with this.")
        try:
            yield
        finally:
            _kernel.ReleaseMutex(held)
    finally:
        _kernel.CloseHandle(held)


def _described(ask, target, kind: int) -> tuple[str, str]:
    """Return the owner and the rights of an object as Windows writes them in text."""
    found, text = ctypes.c_void_p(), ctypes.c_wchar_p()
    failed = ask(target, kind, OWNER_AND_RIGHTS, None, None, None, None, ctypes.byref(found))
    if failed:
        raise ctypes.WinError(failed)
    try:
        if not _windows.ConvertSecurityDescriptorToStringSecurityDescriptorW(
                found, 1, OWNER_AND_RIGHTS, ctypes.byref(text), None):
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            owner, _, rights = text.value.removeprefix("O:").partition("D:")
            return owner, rights
        finally:
            _free(text)
    finally:
        _free(found)


def only_ours(path: Path) -> bool:
    """Say whether nobody but this Windows user, the system and administrators has a right to this file or folder."""
    this_user, _ = _described(_windows.GetSecurityInfo, ctypes.c_void_p(-1), PROCESS)  # -1 is this program itself.
    owner, rights = _described(_windows.GetNamedSecurityInfoW, ctypes.c_wchar_p(str(path)), FILE)
    # Each right is (kind;flags;what;;;who). A file without any list is open to all. An unknown form is not trusted.
    if owner != this_user or not re.fullmatch(r"[A-Z]*(\([^()]*\))+", rights):
        return False
    listed = [one.split(";") for one in re.findall(r"\(([^()]*)\)", rights)]
    return all(one[0] == "D" or (one[0] == "A" and one[-1] in TRUSTED | {this_user}) for one in listed)
