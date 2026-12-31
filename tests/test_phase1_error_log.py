"""Errors are kept in local files without their text. A made-up secret stands for any private value."""

import asyncio
import json
import logging
import os
import subprocess

import pytest
from sqlalchemy.exc import OperationalError
from starlette.requests import Request

from app import __main__ as main, error_log


SECRET = "made-up private words"


@pytest.fixture
def kept(tmp_path, monkeypatch):
    """Log to this folder for one test, in files of 600 bytes."""
    monkeypatch.setattr(error_log, "FOLDER", tmp_path / "logs")
    monkeypatch.setattr(error_log, "MAX_BYTES", 600)
    handlers = []

    def start():
        handlers.append(error_log.keep(main.log, "app"))
        return error_log.FOLDER

    yield start
    for one in handlers:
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


def test_only_this_account_may_read_them(kept, tmp_path):
    if os.name == "nt":  # Everyone may read what is made in the folder above, unless it says otherwise.
        subprocess.run(["icacls", tmp_path, "/grant", "*S-1-1-0:(OI)(CI)(RX)"], capture_output=True, check=True)
    folder = kept()
    fail(ValueError(SECRET))
    if os.name != "nt":
        assert folder.stat().st_mode & 0o777 == 0o700
        return
    for path in (folder, folder / "app.log"):
        rights = subprocess.run(["icacls", path], capture_output=True, text=True, check=True).stdout
        names = {line.replace(str(path), "").split(":(")[0].strip() for line in rights.splitlines() if ":(" in line}
        assert names == {"NT AUTHORITY\\SYSTEM", "BUILTIN\\Administrators", "OWNER RIGHTS"}


def test_a_log_that_cannot_be_written_changes_no_answer(kept, tmp_path):
    (tmp_path / "logs").write_text("a file is in the way")
    kept()
    status, answer = fail(ValueError(SECRET))
    assert (status, answer["error"]["code"]) == (500, "failed") and SECRET not in str(answer)
