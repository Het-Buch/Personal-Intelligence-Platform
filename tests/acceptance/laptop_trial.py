"""Measure the app on this laptop against the limits in the evaluation plan. Everything in it is made up.

Run one of the two alone, from the project root: speed on a quiet laptop, memory during normal work.
    python -B -m pytest -s -p no:cacheprovider tests/acceptance/laptop_trial.py::test_speed
    python -B -m pytest -s -p no:cacheprovider tests/acceptance/laptop_trial.py::test_memory
"""

from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import date, timedelta
import math
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests" / "integration")]

from app import runner  # noqa: E402
from app.database import WORKER_ROLE, create_database_engine  # noqa: E402
from test_phase1_import import GOOD, GUEST, GUEST_SOURCE, OWNER, SOURCE, made_up_imports, price_file  # noqa: E402
from test_phase1_sign_in import serving  # noqa: E402
from test_phase1_startup import PATCHED_BIN, cluster, running_api  # noqa: E402, F401


SCALE = float(os.environ.get("PIP_TRIAL_SCALE", "1"))  # Less than 1 only tries the script. It measures nothing.
pytestmark = pytest.mark.parametrize("cluster", [PATCHED_BIN], indirect=True)


def say(text):
    print(f"  {text}", flush=True)


def bars(amount, first=0):
    """Give daily prices of 100 instruments, each with its own day."""
    for number in range(first, first + amount):
        day = (date(2026, 12, 30) - timedelta(days=number // 100)).isoformat()
        yield {"listing_id": f"TEST-{number % 100}", "source_record_id": f"bar-{number}", "session_date": day,
               "available_at": f"{day}T18:30:00+05:30"}


def keep(made, browser, source, amount, first=0):
    """Import and confirm a file. Return the import and the seconds that it took."""
    file, begun = price_file(*bars(amount, first)), time.perf_counter()
    answer = made.upload(browser, file, source=source)
    assert answer.status == 201 and answer.result["counts"]["ready"] == amount, answer.text[:500]
    assert made.confirm(browser, answer.result).status == 201
    return answer.result, time.perf_counter() - begun


def nearest_rank(times, share=0.95):
    return sorted(times)[math.ceil(share * len(times)) - 1]


def test_speed(cluster, monkeypatch, tmp_path):
    made = made_up_imports(cluster, monkeypatch, tmp_path)
    begun = time.perf_counter()
    with running_api(made.api_env, tmp_path):
        say(f"Cold start of the app: {time.perf_counter() - begun:.1f} s.")
    bar_count, reads, writes = (max(4, int(amount * SCALE)) for amount in (25_000, 200, 100))
    draft_rows = list(bars(100, 90_000))
    with serving():
        people = []
        for person, source in ((OWNER, SOURCE), (GUEST, GUEST_SOURCE)):
            browser = made.visitor(person)
            kept, _ = keep(made, browser, source, bar_count)
            draft = made.upload(browser, price_file(*draft_rows), source=source).result
            people.append((browser, kept, draft))
        assert made.kept() == 2 * bar_count
        slow = []

        def timed(kind, action, expected):
            begun = time.perf_counter()
            answer = action()
            took = time.perf_counter() - begun
            assert answer.status == expected, (kind, answer.text[:300])
            slow.append((kind, took))

        def work(person, count, kinds):
            browser, kept, draft = person
            for number in range(count):
                match kinds[number % len(kinds)]:
                    case "list":
                        timed("list", lambda: made.show(browser, kept), 200)
                    case "detail":
                        timed("detail", lambda: made.show(browser, draft), 200)
                    case "session":
                        timed("session", lambda: browser.send("GET", "/session"), 200)
                    case "write":
                        tag = f'"{draft["preview_revision"]}"'
                        row = {**GOOD, **draft_rows[number % 100], "volume": str(number)}
                        timed("write", lambda: made.correct(browser, draft, (2 + number % 100, row), tag=tag), 200)
                        draft["preview_revision"] += 1

        def together(count, *kinds):
            slow.clear()
            with ThreadPoolExecutor(2) as pool:  # One after another for each person, two people at a time.
                for done in [pool.submit(work, person, count // 2, kinds) for person in people]:
                    done.result()
            return list(slow)

        together(20, "list", "detail", "session", "write")
        results = {"reads": together(reads, "list", "detail", "session"), "writes": together(writes, "write")}
        for name, limit in (("reads", 0.5), ("writes", 1.0)):
            for kind in sorted({kind for kind, _ in results[name]}):
                times = [took for one, took in results[name] if one == kind]
                say(f"{kind}: {len(times)} requests, p95 {nearest_rank(times) * 1000:.0f} ms, slowest "
                    f"{max(times) * 1000:.0f} ms. The limit of p95 is {limit * 1000:.0f} ms.")

        owner = people[0][0]
        amount, imports = max(4, int(10_000 * SCALE)), []
        for turn in range(5):
            imports.append(keep(made, owner, SOURCE, amount, first=100_000 + turn * amount)[1])
            say(f"Import {turn + 1} of {amount} rows: {imports[-1]:.1f} s. The limit is 60 s.")
        assert made.kept() == 2 * bar_count + 5 * amount
        again = made.upload(owner, price_file(*bars(amount, 100_000)))
        assert again.result["counts"]["duplicate"] == amount and made.confirm(owner, again.result).status == 201
        assert made.kept() == 2 * bar_count + 5 * amount
        say("The same file again kept nothing new.")
    for name, limit in (("reads", 0.5), ("writes", 1.0)):
        for kind in {kind for kind, _ in results[name]}:
            assert nearest_rank([took for one, took in results[name] if one == kind]) <= limit, kind
    assert max(imports) <= 60


def test_memory(cluster, monkeypatch, tmp_path):
    made = made_up_imports(cluster, monkeypatch, tmp_path)
    seconds, out = max(60, int(1800 * SCALE)), tmp_path / "memory.csv"
    made.sql("UPDATE policy.control SET stopped = false")
    with serving():
        people = [(made.visitor(person), source) for person, source in ((OWNER, SOURCE), (GUEST, GUEST_SOURCE))]
        for browser, source in people:
            keep(made, browser, source, max(4, int(25_000 * SCALE)))
    # Windows starts the database outside our tree, so its first process is named too.
    database = (tmp_path / "data" / "postmaster.pid").read_text().split()[0]
    with running_api(made.api_env, tmp_path):
        jobs = subprocess.Popen([sys.executable, "-B", "-m", "app.runner"], cwd=ROOT, env=made.api_env,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        sampler = subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                                    ROOT / "tools" / "laptop-memory.ps1", "-Roots", f"{os.getpid()},{database}",
                                    "-Seconds", str(seconds), "-Out", out], stdout=subprocess.DEVNULL)
        try:
            number, idle = 0, max(25, 60 * SCALE)
            time.sleep(idle)  # The first minute is the app at rest.
            while sampler.poll() is None:
                # A person at work: a page every three seconds and a small import every minute.
                browser, source = people[number % 2]
                assert browser.send("GET", "/session").status == 200
                if number % 20 == 0:
                    keep(made, browser, source, 200, first=200_000 + number * 200)
                number += 1
                time.sleep(3)
                assert jobs.poll() is None, "The runner stopped."
        finally:
            sampler.kill()
            jobs.kill()
            jobs.wait()
    with out.open(encoding="ascii") as file:
        rows = [{name: float(value) if name != "biggest_other" else value for name, value in row.items()}
                for row in csv.DictReader(file)]
    last = [row for row in rows if row["second"] >= rows[-1]["second"] - 600 * SCALE]
    half = len(last) // 2
    before, after = (sum(row["tree_mib"] for row in part) / len(part) for part in (last[:half], last[half:]))
    least = min(rows, key=lambda row: row["free_mib"])
    say(f"{len(rows)} samples in {rows[-1]['second'] / 60:.0f} minutes, {number} pages opened.")
    rest = [row["tree_mib"] for row in rows if row["second"] <= idle + 5]
    assert rest and min(row["database_processes"] for row in rows) > 0, "The database was not measured."
    say(f"Memory of the app, its jobs, its database and this test: {sum(rest) / len(rest):.0f} MiB at rest, "
        f"{max(row['tree_mib'] for row in rows):.0f} MiB at most.")
    say(f"Last ten minutes: {before:.0f} MiB in the first half, {after:.0f} MiB in the second.")
    say(f"Least free memory: {least['free_mib']:.0f} MiB. The limit is 512. The biggest other program was then "
        f"{least['biggest_other']} with {least['biggest_other_mib']:.0f} MiB.")
    say(f"Most paging: {max(row['pages_per_second'] for row in rows):.0f} pages a second.")
    assert made.value("SELECT count(*) FROM runtime.job WHERE state IN ('failed', 'running')") == "0"
    assert after <= before * 1.05 and least["free_mib"] >= 512
