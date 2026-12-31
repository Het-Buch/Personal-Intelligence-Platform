"""Stand in for a channel to the owner: one small file for each attempt, named by its key.

A file appears whole and is never replaced. So whoever is first decides whether an attempt was sent, for good.
"""

from contextlib import suppress
import os
from uuid import UUID, uuid4

from app.error_log import LOCAL, private_folder


FOLDER = LOCAL / "notices"
VOID = "Not sent.\n"


def _place(key: UUID, text: str) -> bytes:
    """Put this text under the key unless something is there. Return what the key holds now."""
    private_folder(FOLDER, f"{key}.txt")
    draft, final = FOLDER / f"{uuid4()}.draft", FOLDER / f"{key}.txt"
    try:
        with draft.open("xb") as file:
            file.write(text.encode())
            file.flush()
            os.fsync(file.fileno())
        with suppress(FileExistsError):
            os.link(draft, final)  # The second name appears at once and never replaces a file.
    finally:
        draft.unlink(missing_ok=True)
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
