"""Errors are kept in local files without their text. A made-up secret stands for any private value."""

import asyncio
import json
import logging
import os
import subprocess
import sys
import time
from uuid import uuid4

import pytest
from sqlalchemy.exc import OperationalError
from starlette.requests import Request

from app import __main__ as main, error_log, local_sink


SECRET = "made-up private words"


@pytest.fixture
def kept(tmp_path, monkeypatch):
    """Log to this folder for one test, in files of 600 bytes."""
    monkeypatch.setattr(error_log, "FOLDER", tmp_path / "logs")
    monkeypatch.setattr(error_log, "MAX_BYTES", 600)
    monkeypatch.setattr(error_log, "OLDER_FILES", 4)
    handlers = []

    def start():
        handlers.append(error_log.keep(main.log, "app"))
        return error_log.FOLDER

    yield start
    for one in filter(None, handlers):
        main.log.removeHandler(one)
        one.close()


def fail(error):
    """Let a request fail inside the program. Return the status and the answer."""
    async def broken(request):
        raise error

    request = Request({"type": "http", "method": "GET", "path": "/v1/session", "query_string": b"",
                       "headers": [(b"host", b"127.0.0.1:8000")]})
    response = asyncio.run(main.guard(request, broken))
    return response.status_code, json.loads(response.body)


def test_files_rotate_and_hold_no_private_text(kept):
    folder = kept()
    asked = [fail(ValueError(SECRET))[1]["request_id"] for _ in range(40)]
    status, _ = fail(OperationalError(SECRET, {"value": SECRET}, ValueError(SECRET)))
    assert status == 503
    # A library shares this logger and can log any text. A record of our own can still carry an error.
    main.log.error(SECRET)
    main.log.handle(main.log.makeRecord(main.log.name, logging.ERROR, main.__file__, 1, "Ours.", (),
                                        (ValueError, ValueError(SECRET), None)))
    files = sorted(folder.iterdir())
    assert [file.name for file in files] == ["app.log", *(f"app.log.{number}" for number in range(1, 5))]
    assert all(file.stat().st_size <= 600 for file in files)
    text = "".join(file.read_text(encoding="utf-8") for file in files)
    assert SECRET not in text and str(error_log.ROOT) not in text and text.count("Ours.") == 1
    assert f"Request {asked[-1]} failed: ValueError at app/__main__.py:" in text and asked[0] not in text


def share(path):
    """Let everyone read this file, or this folder and what is made in it later."""
    rights = "*S-1-1-0:(OI)(CI)(RX)" if path.is_dir() else "*S-1-1-0:(R)"
    subprocess.run(["icacls", path, "/grant", rights], capture_output=True, check=True)


def test_only_this_account_may_read_them(kept, tmp_path):
    share(tmp_path)
    folder = kept()
    fail(ValueError(SECRET))
    for path in (folder, folder / "app.log"):
        rights = subprocess.run(["icacls", path], capture_output=True, text=True, check=True).stdout
        names = {line.replace(str(path), "").split(":(")[0].strip() for line in rights.splitlines() if ":(" in line}
        assert names == {"NT AUTHORITY\\SYSTEM", "BUILTIN\\Administrators", "OWNER RIGHTS"}


def test_a_folder_that_others_may_open_is_not_used(kept, tmp_path, monkeypatch, caplog):
    """A folder from before, or one file in it, can be open to everyone. Nothing more may go there."""
    key, notices = uuid4(), tmp_path / "notices"
    monkeypatch.setattr(local_sink, "FOLDER", notices)
    for folder in (error_log.FOLDER, notices):
        folder.mkdir()
        share(folder)
    kept()
    status, answer = fail(ValueError(SECRET))
    assert (status, answer["error"]["code"]) == (500, "failed") and not list(error_log.FOLDER.iterdir())
    assert "No log file is kept." in caplog.text and str(tmp_path) not in caplog.text
    for use in (local_sink.send, local_sink.look_up):
        with pytest.raises(PermissionError):
            use(key, "made-up notice")
    assert not list(notices.iterdir())

    # A private folder with one file in it that everyone may read.
    for folder, name in ((error_log.FOLDER, "app.log.1"), (notices, f"{key}.txt")):
        folder.rmdir()
        folder.mkdir(mode=0o700)
        (folder / name).write_text("older")
        share(folder / name)
    kept()
    fail(ValueError(SECRET))
    assert [file.name for file in error_log.FOLDER.iterdir()] == ["app.log.1"]
    with pytest.raises(PermissionError):
        local_sink.look_up(key, "older")


def test_the_window_shows_no_text_of_a_library_problem(monkeypatch):
    """The server logs a failed start as a message, with the text of the error in it."""
    monkeypatch.setattr(logging.root, "handlers", [])
    monkeypatch.setattr(logging.root, "level", logging.root.level)
    error_log.show()
    line = logging.root.handlers[0].format

    def record(level, text, error=None):
        return logging.LogRecord("a.library", level, logging.__file__, 1, text, (), error and (type(error), error, None))

    assert line(record(logging.ERROR, SECRET, ValueError(SECRET))).endswith(" ERROR a.library ValueError at app")
    assert line(record(logging.WARNING, SECRET)).endswith(" WARNING a.library")
    assert line(record(logging.INFO, "Started.")).endswith(" INFO Started.")


def test_a_failed_start_shows_no_private_text(tmp_path):
    """Start the real programs with an error that holds a private value. Read the window and the file."""
    planted = "import runpy, sys\nfrom app import database\n" \
              "def fail(*_, **__):\n    raise ValueError(sys.argv.pop())\n" \
              "database.create_database_engine = fail\nrunpy.run_module(sys.argv.pop(), run_name='__main__')"
    for program, name in (("app", "app"), ("app.runner", "runner")):
        ended = subprocess.run([sys.executable, "-B", "-c", planted, SECRET, program], cwd=error_log.ROOT,
                               capture_output=True, text=True, timeout=60,
                               env={**os.environ, "PIP_LOCAL_FOLDER": str(tmp_path)})
        kept = (tmp_path / "logs" / f"{name}.log").read_text(encoding="utf-8")
        assert ended.returncode != 0 and "ValueError at " in kept and "ValueError at " in ended.stderr, ended.stderr
        assert SECRET not in kept + ended.stdout + ended.stderr


@pytest.mark.parametrize("step", ["_open", "doRollover", "format"])
def test_a_line_that_cannot_be_written_shows_no_private_text(kept, monkeypatch, capsys, step):
    """The disk can fail when the file is opened, changed or written. The answer stays the same."""
    def fails(*_):
        raise OSError(SECRET)

    kept()
    monkeypatch.setattr(main.log.handlers[-1], step, fails)
    answers = [fail(ValueError(SECRET)) for _ in range(12)]
    assert all((status, answer["error"]["code"]) == (500, "failed") for status, answer in answers)
    shown = "".join(capsys.readouterr())
    assert "A line of the log was lost: OSError at " in shown and SECRET not in shown


def test_each_day_has_its_file_and_old_ones_go(kept, tmp_path):
    day = 86400
    folder = tmp_path / "logs"
    folder.mkdir(mode=0o700)
    for name, age in (("app.log.1", 12.9), ("app.log.2", 13.1), ("app.log.3", 20), ("runner.log.1", 20)):
        (folder / name).write_text("old")
        os.utime(folder / name, (time.time() - age * day,) * 2)
    kept()  # A start removes old files of its own program only.
    assert sorted(file.name for file in folder.iterdir()) == ["app.log.1", "runner.log.1"]
    fail(ValueError())
    fail(ValueError())
    assert len((folder / "app.log").read_text().splitlines()) == 2 and not (folder / "app.log.2").exists()
    first = (folder / "app.log").read_text().replace(time.strftime("%Y-%m-%d"), "2026-01-01")
    main.log.handlers[-1].close()
    (folder / "app.log").write_text(first)
    os.utime(folder / "app.log.1", (time.time() - 13.1 * day,) * 2)
    fail(ValueError())  # The first line of a new day starts a new file and removes what is too old by now.
    assert len((folder / "app.log").read_text().splitlines()) == 1
    assert (folder / "app.log.1").read_text() == first and not (folder / "app.log.2").exists()


def test_a_log_that_cannot_be_written_changes_no_answer(kept, tmp_path):
    (tmp_path / "logs").write_text("a file is in the way")
    kept()
    status, answer = fail(ValueError(SECRET))
    assert (status, answer["error"]["code"]) == (500, "failed") and SECRET not in str(answer)
