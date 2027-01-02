"""The journal keeps made-up deletions in order, sealed, and shows every gap."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
import json
import os
import shutil
import subprocess
import sys
from threading import Thread
from uuid import uuid4

import pytest

from app import backup, journal, runner, secret_store
from app.database import pinned


JOURNAL, CUTOFF = uuid4(), "2027-01-01T12:00:00+05:30"
SCOPE = uuid4(), uuid4()


@pytest.fixture
def keys(tmp_path, monkeypatch):
    """Use a folder, a checkpoint name and a pair of keys for this test only."""
    monkeypatch.setattr(journal, "FOLDER", tmp_path / "journal")
    monkeypatch.setattr(journal, "LATEST", f"test/{uuid4()}")
    secret_store.save(journal.LATEST, journal.text_of(journal.zero(JOURNAL)))
    made = []
    for name in ("owner.txt", "other.txt"):
        program = pinned("age", "age/age-keygen.exe")
        subprocess.run([program, "-o", tmp_path / name], check=True, capture_output=True)
        made += [tmp_path / name, subprocess.run([program, "-y", tmp_path / name], check=True, capture_output=True,
                                                 text=True).stdout.strip()]
    yield made
    secret_store.remove(journal.LATEST)


def fill(recipient, amount=3):
    """Add this many entries and return what each was made from."""
    prior, made = journal.START, []
    for number in range(1, amount + 1):
        made.append((JOURNAL, number, uuid4(), uuid4(), CUTOFF, prior, recipient))
        prior = put(*made[-1])
    return made


def put(name, number, request, target, cutoff, prior, recipient):
    made = journal.entry(name, number, request, *SCOPE, target, cutoff, prior)
    journal.add(made, recipient)
    return journal.digest(made)


def refused(action, words):
    with pytest.raises(journal.JournalError, match=words):
        action()


def test_entries_are_sealed_and_open_in_order(keys):
    key, recipient, other, _ = keys
    made = fill(recipient)
    entries = journal.read(key, journal.latest())
    assert [(one["number"], one["request"], one["target"]) for one in entries] == [
        (number, str(request), str(target)) for _, number, request, target, *_ in made]
    for file, (_, _, _, target, *_) in zip(sorted(journal.FOLDER.glob("*.age")), made, strict=True):
        assert file.suffix == ".age" and str(target).encode() not in file.read_bytes()
    refused(lambda: journal.read(other, journal.latest()), "cannot be opened")


def test_every_gap_shows(keys):
    """A journal that was cut is valid in itself. Only the checkpoint shows what is missing."""
    key, recipient, *_ = keys
    fill(recipient)
    first, second, last = sorted(journal.FOLDER.glob("*.age"))
    mark = journal.latest()
    refused(lambda: journal.read(key, None), "no checkpoint")
    refused(lambda: journal.read(key, {**mark, "number": 2}), "end at its checkpoint")
    refused(lambda: journal.read(key, {**mark, "journal": str(uuid4())}), "follow")
    for file, words in ((last, "end at its checkpoint"), (second, "follow"), (first, "follow")):
        kept = file.read_bytes()
        file.unlink()
        refused(lambda: journal.read(key, mark), words)
        file.write_bytes(kept[:-1] + bytes([kept[-1] ^ 1]))
        refused(lambda: journal.read(key, mark), "cannot be opened")
        file.write_bytes(kept)
    shutil.copy(last, last.with_name(last.name.replace("000000000003", "000000000004")))
    refused(lambda: journal.read(key, mark), "follow")


def test_a_repeat_after_a_crash_keeps_the_first_entry(keys, monkeypatch):
    key, recipient, *_ = keys
    made = fill(recipient, 2)
    before = {file.name: file.read_bytes() for file in journal.FOLDER.glob("*.age")}
    assert put(*made[-1]) == journal.latest()["digest"]  # All of it was done.
    third = (JOURNAL, 3, uuid4(), uuid4(), CUTOFF, journal.latest()["digest"], recipient)
    with monkeypatch.context() as patch:  # It stops between the file and the checkpoint.
        patch.setattr(secret_store, "save", lambda *_: (_ for _ in ()).throw(OSError("stopped")))
        with pytest.raises(OSError):
            put(*third)
    sealed = (journal.FOLDER / f"000000000003-{third[2]}.age").read_bytes()
    refused(lambda: put(*third[:2], uuid4(), *third[3:]), "ahead of its checkpoint")
    put(*third)
    assert (journal.FOLDER / f"000000000003-{third[2]}.age").read_bytes() == sealed
    assert all((journal.FOLDER / name).read_bytes() == content for name, content in before.items())
    assert len(journal.read(key, journal.latest())) == 3 and not list(journal.FOLDER.glob("*.draft"))


def test_only_the_next_entry_and_a_plain_key_are_taken(keys):
    _, recipient, *_ = keys
    (_, _, request, target, _, _, _), = fill(recipient, 1)
    prior = journal.latest()["digest"]
    for number, before, where in ((3, prior, JOURNAL), (2, journal.START, JOURNAL), (2, prior, uuid4()),
                                  (1, journal.START, JOURNAL)):
        refused(lambda: put(where, number, uuid4(), target, CUTOFF, before, recipient), "follow")
    for key in ("", "ssh-ed25519 AAAA", recipient.upper(), recipient + "\n", "age1tag1" + "q" * 54):
        refused(lambda: put(JOURNAL, 2, request, target, CUTOFF, prior, key), "public key")
    assert len(list(journal.FOLDER.glob("*.age"))) == 1


def test_the_copy_never_goes_back(keys, tmp_path, monkeypatch):
    _, recipient, *_ = keys
    place = tmp_path / "copy" / journal.COPY
    monkeypatch.setenv("PIP_CHECKPOINT_FOLDER", str(place.parent))
    fill(recipient, 2)
    older = {"journal": str(JOURNAL), "number": 1, "digest": "1" * 64}
    newest = journal.latest()
    secret_store.save(journal.LATEST, json.dumps(older).encode())
    # A slow writer waits for the one that moves the checkpoint, and then copies the newest one.
    with journal.writing():
        slow = Thread(target=journal.publish)
        slow.start()
        slow.join(0.5)
        assert slow.is_alive() and not place.exists()
        secret_store.save(journal.LATEST, json.dumps(newest).encode())
    slow.join(10)
    assert json.loads(place.read_bytes()) == newest
    journal.publish()
    for other in (older, {**newest, "digest": "2" * 64}, {**newest, "journal": str(uuid4()), "number": 9}):
        secret_store.save(journal.LATEST, json.dumps(other).encode())
        refused(journal.publish, "newer, or it belongs")
        assert json.loads(place.read_bytes()) == newest
    secret_store.remove(journal.LATEST)  # A lost checkpoint does not count as no deletion at all.
    refused(journal.publish, "is missing")


def test_one_lock_and_one_folder_for_a_checkpoint(keys, tmp_path, monkeypatch):
    """Another folder setting leads to the same lock, and a folder without the entries is refused."""
    key, recipient, *_ = keys
    place = tmp_path / "copy" / journal.COPY
    monkeypatch.setenv("PIP_CHECKPOINT_FOLDER", str(place.parent))
    fill(recipient, 1)
    journal.publish()
    full = journal.FOLDER
    program = "import sys; from app import secret_store\nwith secret_store.alone(sys.argv[1], 0.2): print('free')"

    def other_program():
        return subprocess.run([sys.executable, "-B", "-c", program, journal.LATEST], capture_output=True, text=True,
                              env={**os.environ, "PIP_LOCAL_FOLDER": str(tmp_path / "elsewhere")})

    def take():
        with secret_store.alone(journal.LATEST, 0.2):
            return "free"

    with journal.writing(), ThreadPoolExecutor(1) as thread:
        monkeypatch.setattr(journal, "FOLDER", tmp_path / "elsewhere" / "journal")
        assert "TimeoutError" in other_program().stderr
        with pytest.raises(TimeoutError):
            thread.submit(take).result()
    assert other_program().stdout.strip() == "free" and take() == "free"

    mark, second = journal.latest(), (JOURNAL, 2, uuid4(), uuid4(), CUTOFF, journal.latest()["digest"], recipient)
    for action in (journal.publish, lambda: put(*second)):
        refused(action, "has not every entry")
    assert journal.latest() == mark == json.loads(place.read_bytes()) and not list(journal.FOLDER.glob("*.age"))
    monkeypatch.setattr(journal, "FOLDER", full)
    put(*second)
    journal.publish()
    first, last = sorted(full.glob("*.age"))
    content = first.read_bytes()
    first.unlink()
    for action in (journal.publish, lambda: put(*second),
                   lambda: put(JOURNAL, 3, *second[2:5], journal.latest()["digest"], recipient)):
        refused(action, "has not every entry")
    first.write_bytes(content)
    journal.publish()
    assert len(journal.read(key, json.loads(place.read_bytes()))) == 2


def test_the_journal_begins_once(keys, tmp_path, monkeypatch):
    _, recipient, *_ = keys
    monkeypatch.setenv("PIP_CHECKPOINT_FOLDER", str(tmp_path / "copy"))
    database = []

    def keep(wanted):
        if wanted and not database:
            database.append(str(wanted))
        return database[0] if database else None

    def stop(wanted):
        if wanted:
            raise OSError("stopped")

    # Without a checkpoint nothing goes on. An earlier zero of another database is used as it is.
    secret_store.remove(journal.LATEST)
    refused(lambda: put(JOURNAL, 1, uuid4(), uuid4(), CUTOFF, journal.START, recipient), "is missing")
    refused(journal.publish, "is missing")
    with pytest.raises(OSError):  # It stops after the zero and before the database.
        journal.start(stop)
    begun = journal.latest()
    assert begun == {"journal": begun["journal"], "number": 0, "digest": journal.START}
    journal.start(keep)
    journal.start(keep)
    assert journal.latest() == begun and database == [begun["journal"]]
    assert json.loads((tmp_path / "copy" / journal.COPY).read_bytes()) == begun
    # A zero of another journal is not replaced, and does not replace one.
    secret_store.save(journal.LATEST, journal.text_of(journal.zero(JOURNAL)))
    refused(journal.publish, "another journal")
    refused(lambda: journal.start(keep), "not on this laptop")
    database.clear()
    refused(lambda: journal.start(keep), "earlier journal")
    secret_store.remove(journal.LATEST)
    refused(lambda: journal.start(keep), "earlier journal")  # The copy is still there.
    (tmp_path / "copy" / journal.COPY).unlink()
    (journal.FOLDER / "000000000001-left.age").write_bytes(b"left")
    refused(lambda: journal.start(keep), "earlier journal")
    assert journal.latest() is None and not database


def test_a_copy_is_trusted_whole_or_not_at_all(keys, tmp_path, monkeypatch):
    monkeypatch.setattr(backup, "TRUSTED", f"{journal.LATEST}/{{}}")
    first, second = (f"2027010{day}T100000Z-{uuid4()}" for day in (1, 2))
    mark = {"journal": str(JOURNAL), "number": 2, "digest": "a" * 64}
    one, two = {"backup": first, "digest": "b" * 64}, {"backup": second, "digest": "c" * 64}

    def copy(newest, *backups):
        place = tmp_path / str(uuid4())
        place.mkdir()
        for name, content in ((journal.COPY, newest), *((f"{made['backup']}.json", made) for made in backups)):
            (place / name).write_text(json.dumps(content))
        return place

    def known():
        found = [journal.latest()]
        for name in (first, second):
            try:
                found.append(secret_store.load(backup.TRUSTED.format(name)).decode())
            except LookupError:
                found.append(None)
        return found

    try:
        begun = journal.zero(JOURNAL)
        secret_store.remove(journal.LATEST)
        assert backup.trust(copy(begun)) == (0, []) and known() == [begun, None, None]
        with pytest.raises(backup.BackupError):
            backup.trust(copy(journal.zero(uuid4())))
        assert backup.trust(copy(mark, one)) == (2, [first]) and known() == [mark, "b" * 64, None]
        assert backup.trust(copy(mark, one)) == (2, [first])
        for newest, old in ((begun, one), ({**mark, "number": 1}, one), ({**mark, "digest": "d" * 64}, one),
                            ({**mark, "journal": str(uuid4()), "number": 3}, one), ({**mark, "number": "3"}, one),
                            ({**mark, "number": 3, "more": 1}, one), ([], one),
                            ({**mark, "number": 3}, {**one, "digest": "d" * 64}),
                            ({**mark, "number": 3}, {**one, "digest": "short"})):
            with pytest.raises(backup.BackupError):  # The second backup is good, and still nothing of this is kept.
                backup.trust(copy(newest, two, old))
            assert known() == [mark, "b" * 64, None]
        place = copy({**mark, "number": 3}, two)
        (place / f"{second}.json").rename(place / f"{first}.json")
        with pytest.raises(backup.BackupError):
            backup.trust(place)
        assert known() == [mark, "b" * 64, None]
    finally:
        for name in (first, second):
            secret_store.remove(backup.TRUSTED.format(name))


def test_an_old_or_missing_backup_is_named(monkeypatch, caplog):
    def load(_):
        if made is None:
            raise LookupError
        return made.isoformat().encode()

    monkeypatch.setattr(secret_store, "load", load)
    for hour, (age, warned) in enumerate(((None, 1), (25, 1), (23, 0))):
        made = age and datetime.now(UTC) - timedelta(hours=age)
        caplog.clear()
        for _ in range(3):  # It is said once in an hour.
            runner.look_at_backup(f"test {hour}")
        assert caplog.text.count("no backup of the last 24 hours") == warned
