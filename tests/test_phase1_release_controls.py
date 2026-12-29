from datetime import datetime, timedelta, timezone
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import socket
import subprocess
import sys
from threading import Thread

import pytest


PORT = 5000
HOST = "127.0.0.1"
PACKAGE = "phase1-release-fixture"
WHEEL = "phase1_release_fixture-1.0-py3-none-any.whl"
ARTIFACT = b"Made-up package bytes for the release control tests."


@pytest.mark.parametrize(
    ("filename", "age_days", "wrong_hash", "error", "downloads"),
    [
        (WHEEL, 1, False, "No matching distribution", 0),
        ("phase1_release_fixture-1.0.tar.gz", 30, False, "No matching distribution", 0),
        (WHEEL, 30, True, "DO NOT MATCH THE HASHES", 1),
    ],
)
def test_pip_rejects_unqualified_artifact(
    tmp_path, filename, age_days, wrong_hash, error, downloads,
):
    uploads = datetime.now(timezone.utc) - timedelta(days=age_days)
    digest = sha256(ARTIFACT).hexdigest()
    asset_path = f"/files/{filename}"
    project_path = f"/simple/{PACKAGE}/"
    index = json.dumps({
        "meta": {"api-version": "1.1"},
        "name": PACKAGE,
        "files": [{
            "filename": filename,
            "url": asset_path,
            "hashes": {"sha256": digest},
            "upload-time": uploads.isoformat(),
        }],
    }).encode()
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            requests.append(self.path)
            if self.path == project_path:
                content, media = index, "application/vnd.pypi.simple.v1+json"
            elif self.path == asset_path:
                content, media = ARTIFACT, "application/octet-stream"
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", media)
            self.send_header("Content-Length", str(len(content)))
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, *_):
            pass

    class IndexServer(ThreadingHTTPServer):
        allow_reuse_address = False

    pin = tmp_path / "fixture.txt"
    expected = "0" * 64 if wrong_hash else digest
    pin.write_text(f"{PACKAGE}==1.0 --hash=sha256:{expected}\n", encoding="ascii")
    with IndexServer((HOST, PORT), Handler) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            result = subprocess.run(
                [sys.executable, "-I", "-m", "pip", "--isolated",
                 "--disable-pip-version-check", "--no-cache-dir", "download",
                 "--only-binary=:all:", "--require-hashes", "--uploaded-prior-to", "P7D",
                 "--no-deps", "--index-url", f"http://{HOST}:{PORT}/simple/",
                 "--trusted-host", HOST, "--dest", str(tmp_path), "-r", str(pin)],
                capture_output=True, text=True, timeout=30,
            )
        finally:
            server.shutdown()
            thread.join()
    with socket.socket() as probe:
        probe.settimeout(1)
        assert probe.connect_ex((HOST, PORT)) != 0
    assert result.returncode != 0
    assert project_path in requests
    assert requests.count(asset_path) == downloads
    assert error in result.stderr
