"""Stand in for a channel to the owner: one small file for each attempt, named by its key.

A file appears whole and is never replaced. So whoever is first decides whether an attempt was sent, for good.
"""

from contextlib import suppress
import os
from uuid import UUID, uuid4

from app.error_log import LOCAL


FOLDER = LOCAL / "notices"
VOID = "Not sent.\n"


def _place(key: UUID, text: str) -> bool:
    """Put this text under the key unless something is there. Say whether the key now holds this text."""
    FOLDER.mkdir(mode=0o700, parents=True, exist_ok=True)
    draft, final = FOLDER / f"{uuid4()}.draft", FOLDER / f"{key}.txt"
    try:
        with draft.open("x", encoding="utf-8", newline="\n") as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        with suppress(FileExistsError):
            os.link(draft, final)  # The second name appears at once and never replaces a file.
    finally:
        draft.unlink(missing_ok=True)
    return final.read_text(encoding="utf-8") == text


def send(key: UUID, text: str) -> bool:
    """Send once. False means that a later look found nothing and closed this attempt."""
    return _place(key, text)


def look_up(key: UUID) -> bool:
    """Say whether the attempt was sent. If not, a worker that wakes up later can no longer send it."""
    return not _place(key, VOID)
