"""A slow, cut or missing connection never leaves half a change or makes one twice."""

from hashlib import sha256
import http.client
import json
import socket
import time

import pytest

from app import sign_in
from test_phase1_import import OWNER, SOURCE, made_up_imports, price_file, record
from test_phase1_sign_in import API_PORT, ORIGIN, serving
from test_phase1_startup import PATCHED_BIN, cluster  # noqa: F401


@pytest.mark.parametrize("cluster", [PATCHED_BIN], indirect=True)
def test_weak_connection(cluster, monkeypatch, tmp_path):
    made = made_up_imports(cluster, monkeypatch, tmp_path)
    tried, connect = [], socket.socket.connect

    def local_only(self, address):
        if address[0] not in ("127.0.0.1", "::1"):
            tried.append(address)
            raise OSError("There is no internet.")
        return connect(self, address)

    monkeypatch.setattr(socket.socket, "connect", local_only)

    def begin(browser, path, size, **extra):
        """Send only the head of a request."""
        line = http.client.HTTPConnection("127.0.0.1", API_PORT, timeout=40)
        line.putrequest("POST", f"/v1{path}")
        for name, text in {"Origin": ORIGIN, "Content-Length": str(size), sign_in.TOKEN_HEADER: browser.token,
                           "Cookie": "; ".join(f"{name}={text}" for name, text in browser.cookies.items()),
                           **extra}.items():
            line.putheader(name, text)
        line.endheaders()
        return line

    with serving():
        owner = made.visitor(OWNER)
        file = price_file(*(record(number) for number in range(1, 201)))
        address = f"/imports?source={SOURCE.strip(chr(39))}&schema=eod-v1"

        # The line breaks in the middle of the file.
        line = begin(owner, address, len(file), **{"Content-Type": "text/csv"})
        line.send(file[:len(file) // 2])
        time.sleep(1)
        line.close()
        time.sleep(1)
        assert made.value("SELECT count(*) FROM ingest.batch") == "0"

        # The same file arrives slowly, at about the 150 kb/s of the weak profile.
        line = begin(owner, address, len(file), **{"Content-Type": "text/csv"})
        for start in range(0, len(file), 3750):
            line.send(file[start:start + 3750])
            time.sleep(0.2)
        answer = line.getresponse()
        item = json.loads(answer.read())["result"]
        line.close()
        assert answer.status == 201 and item["counts"]["ready"] == 200

        # The change is kept, but its answer never arrives. A repeat with the same key gets the same receipt.
        key = sha256(b"weak").hexdigest()
        body = json.dumps({"preview_revision": 1}).encode()
        line = begin(owner, f"/imports/{item['import_id']}/confirm", len(body),
                     **{"Content-Type": "application/json", "Idempotency-Key": key})
        line.send(body)
        until = time.monotonic() + 30
        while not (first := made.value("SELECT id FROM ingest.receipt")):
            assert time.monotonic() < until
            time.sleep(0.2)
        line.close()
        again = made.confirm(owner, item, key=key)
        assert again.status in (200, 201) and again.result["receipt"]["id"] == first, again.text
        assert made.kept() == 200
        assert made.value("SELECT count(*) FROM ingest.receipt") == "1"
        assert made.value("SELECT count(*) FROM runtime.job WHERE kind = 'import_summary'") == "1"
    assert not tried  # Nothing here even asked for the internet.
