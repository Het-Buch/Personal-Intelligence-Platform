"""Keep what went wrong in a file on this computer, so that it can be traced after the window has closed.

The text of an error can hold a private value. Only its class, its database code and its place in our code are kept.
"""

from contextlib import suppress
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path

from app.database import ROOT


APP = ROOT / "app"
LOCAL = Path(os.environ.get("PIP_LOCAL_FOLDER") or Path.home() / ".personal-intelligence-platform")
FOLDER = LOCAL / "logs"
MAX_BYTES = 1_000_000
OLDER_FILES = 4


def trace(error: Exception) -> str:
    """Name an error without its text, and the last line of our own code that it passed."""
    place, step = "app", error.__traceback__
    while step:
        file = Path(step.tb_frame.f_code.co_filename)
        if file.is_relative_to(APP):
            place = f"{file.relative_to(ROOT).as_posix()}:{step.tb_lineno}"
        step = step.tb_next
    cause = getattr(error, "orig", None) or error  # The driver's own error tells a timeout from a refusal.
    return " ".join(filter(None, (type(cause).__name__, getattr(cause, "sqlstate", None), "at", place)))


class _Line(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        # The usual format adds the text of an error when a record carries one.
        return f"{self.formatTime(record)} {record.levelname} {record.getMessage()}"


def keep(logger: logging.Logger, program: str) -> logging.Handler:
    """Write the messages of our own code to a file too. A file that cannot be written never stops the program."""
    with suppress(OSError):
        FOLDER.mkdir(mode=0o700, parents=True, exist_ok=True)  # Only this account may open what is in it.
    # ponytail: one process for each file. On Windows a second one would keep the first from changing files.
    file = RotatingFileHandler(FOLDER / f"{program}.log", maxBytes=MAX_BYTES, backupCount=OLDER_FILES,
                               encoding="utf-8", delay=True)
    file.setFormatter(_Line())
    file.addFilter(lambda record: Path(record.pathname).is_relative_to(APP))  # A library can log any text.
    logger.addHandler(file)
    return file
