"""Stand in for a channel to the owner: one small file for each attempt, named by its key.

A file appears whole, and only erase() replaces it. So whoever is first decides whether an attempt was sent, for good.
"""

from contextlib import contextmanager, suppress
import os
from uuid import UUID, uuid4

from app.error_log import LOCAL, private_folder


FOLDER = LOCAL / "notices"
VOID = "Not sent.\n"


@contextmanager
def _draft(key: UUID, text: str):
    """Write the text under a name of its own first. A crash can leave it, so the key is in the name."""
    private_folder(FOLDER, f"{key}*")
    draft = FOLDER / f"{key}.{uuid4()}.draft"
    try:
        with draft.open("xb") as file:
            file.write(text.encode())
            file.flush()
            os.fsync(file.fileno())
        yield draft
    finally:
        draft.unlink(missing_ok=True)


def _place(key: UUID, text: str) -> bytes:
    """Put this text under the key unless something is there. Return what the key holds now."""
    final = FOLDER / f"{key}.txt"
    with _draft(key, text) as draft, suppress(FileExistsError):
        os.link(draft, final)  # The second name appears at once and never replaces a file.
    return final.read_bytes()


def send(key: UUID, text: str) -> bool:
    """Send once. False means that a later look found nothing and closed this attempt."""
    return _place(key, text) == text.encode()


def look_up(key: UUID, text: str) -> bool:
    """Say whether this text was sent. If not, a worker that wakes up later can no longer send it."""
    found = _place(key, VOID)
    if found not in (text.encode(), VOID.encode()):
        raise OSError("This file proves nothing.")
    return found == text.encode()


def erase(key: UUID) -> None:
    """Take the text away for good. The name stays taken, so a worker that wakes up later cannot send it again.

    A file that another program holds open raises an OSError. Then ask again later.
    """
    with _draft(key, VOID) as draft:
        os.replace(draft, FOLDER / f"{key}.txt")
    for left in FOLDER.glob(f"{key}.*.draft"):
        left.unlink()
