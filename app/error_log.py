"""Keep what went wrong in a file on this computer, so that it can be traced after the window has closed.

The text of an error can hold a private value. Only its class, its database code and its place in our code are kept.
"""

from contextlib import suppress
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import sys
import time

from app.database import ROOT
from app.secret_store import only_ours


APP = ROOT / "app"
LOCAL = Path(os.environ.get("PIP_LOCAL_FOLDER") or Path.home() / ".personal-intelligence-platform")
FOLDER = LOCAL / "logs"
MAX_BYTES = 1_000_000
OLDER_FILES = 14  # One for each day with errors, or more on a day with many.
DAYS = 14


def trace(error: BaseException) -> str:
    """Name an error without its text, and the last line of our own code that it passed."""
    place, step = "app", error.__traceback__
    while step:
        file = Path(step.tb_frame.f_code.co_filename)
        if file.is_relative_to(APP):
            place = f"{file.relative_to(ROOT).as_posix()}:{step.tb_lineno}"
        step = step.tb_next
    cause = getattr(error, "orig", None) or error  # The driver's own error tells a timeout from a refusal.
    return " ".join(filter(None, (type(cause).__name__, getattr(cause, "sqlstate", None), "at", place)))


def _ours(record: logging.LogRecord) -> bool:
    return Path(record.pathname).is_relative_to(APP)


class _Line(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        """Leave out the text of an error, and what a library says about a problem. It can hold that text too."""
        error = record.exc_info and record.exc_info[1]
        text = record.getMessage() if _ours(record) or record.levelno < logging.WARNING else record.name
        return " ".join(filter(None, (self.formatTime(record), record.levelname, text, error and trace(error))))


class _File(RotatingFileHandler):
    """Start a new file on each new day, so that old lines can be removed as whole files."""

    def shouldRollover(self, record: logging.LogRecord) -> bool:
        if super().shouldRollover(record):
            return True
        with open(self.baseFilename, encoding="utf-8") as file:
            first = file.read(10)
        return bool(first) and first < time.strftime("%Y-%m-%d", time.localtime(record.created))

    def doRollover(self) -> None:
        super().doRollover()
        clear(Path(self.baseFilename))


def clear(log: Path) -> None:
    """Remove the files of this log whose last line is too old. Nothing later than that is in them."""
    # ponytail: a program that logs nothing for weeks keeps its last file until its next line or start.
    for file in log.parent.glob(f"{log.name}*"):
        with suppress(OSError):  # A file in use goes next time.
            if file.stat().st_mtime < time.time() - (DAYS - 1) * 86400:
                file.unlink()


def _safe(handler: logging.Handler) -> logging.Handler:
    """Give an output our own line. When it cannot be written, the usual report would print the text of the error."""
    def failed(record: logging.LogRecord) -> None:
        with suppress(OSError, ValueError):  # The window can be gone too.
            print(f"A line of the log was lost: {trace(sys.exception())}.", file=sys.stderr)

    handler.handleError = failed
    handler.setFormatter(_Line())
    return handler


def private_folder(folder: Path, files: str) -> None:
    """Make a folder for this account alone. Refuse one that is there already if others may open it or these files."""
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    for path in (folder, *folder.glob(files)):
        if path.is_symlink() or path.is_junction() or not only_ours(path):
            raise PermissionError("Others may open this.")


def show() -> None:
    """Write messages to the window, without the text of an error."""
    logging.basicConfig(level=logging.INFO, handlers=[_safe(logging.StreamHandler())])


def keep(logger: logging.Logger, program: str) -> logging.Handler | None:
    """Write the messages of our own code to a file too. A folder that cannot be used never stops the program."""
    try:
        private_folder(FOLDER, f"{program}.log*")
    except OSError as error:
        logger.error("No log file is kept. Use a log folder that only this account may open: %s.", trace(error))
        return None
    clear(FOLDER / f"{program}.log")
    # ponytail: one process for each file. On Windows a second one would keep the first from changing files.
    file = _safe(_File(FOLDER / f"{program}.log", maxBytes=MAX_BYTES, backupCount=OLDER_FILES, encoding="utf-8",
                       delay=True))
    file.addFilter(_ours)
    logger.addHandler(file)
    return file
