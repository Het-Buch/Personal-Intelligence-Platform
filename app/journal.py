"""Keep a sealed record of each deletion outside the database, so that an old backup cannot bring the data back.

The app can add an entry but never open one. Only the owner has the key that opens them.
"""

from contextlib import suppress
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess  # nosec B404
from uuid import UUID, uuid4

from app import secret_store
from app.database import command
from app.error_log import LOCAL, private_folder


FOLDER = Path(os.environ.get("PIP_JOURNAL_FOLDER") or LOCAL / "journal")
LATEST = "journal/latest"  # The newest entry, kept by Windows and not beside the journal.
COPY = "journal.json"
START = "0" * 64
NOTHING = {"journal": None, "number": 0, "digest": START}
RECIPIENT = re.compile("age1[02-9ac-hj-np-z]{58}")  # A plain public key. No plugin and no key of another kind.
NAME = re.compile(r"([0-9]{12})-([0-9a-f-]{36})\.age")


class JournalError(RuntimeError):
    """The journal cannot prove what was deleted."""


def _age(*arguments, **options) -> subprocess.CompletedProcess:
    return subprocess.run(**command("age", "age/age.exe", *arguments), timeout=60, **options)  # nosec B603


def text_of(made: dict) -> bytes:
    """Write an entry in its one form, so that its digest is always the same."""
    return json.dumps(made, sort_keys=True, separators=(",", ":")).encode()


def digest(made: dict) -> str:
    return sha256(text_of(made)).hexdigest()


def latest() -> dict | None:
    try:
        return json.loads(secret_store.load(LATEST))
    except LookupError:
        return None


def writing():
    """Hold the end of the journal still. Whoever moves it, or copies it, does that in here."""
    private_folder(FOLDER, "*.age")
    return secret_store.alone(FOLDER.with_name(f"{FOLDER.name}.lock"))


def publish() -> None:
    """Copy the checkpoint to the other disk. The copy there never goes back or changes to another journal."""
    place = os.environ.get("PIP_CHECKPOINT_FOLDER")
    if not place:
        return
    with writing():
        made, file = latest() or NOTHING, Path(place) / COPY
        known = json.loads(file.read_bytes()) if file.exists() else NOTHING
        if known["number"] and known != made and (
                known["journal"] != made["journal"] or known["number"] >= made["number"]):
            raise JournalError("The copy on the other disk is newer, or it belongs to another journal.")
        copy_out(COPY, made)


def copy_out(name: str, made: dict) -> bool:
    """Keep what a restore trusts in a folder on another disk too. False means that no such folder is set.

    It is not secret, but nobody else may change it.
    """
    place = os.environ.get("PIP_CHECKPOINT_FOLDER")
    if not place:
        return False
    private_folder(Path(place), "*.json")
    final, draft = Path(place) / name, Path(place) / f"{uuid4()}.draft"
    try:
        with draft.open("xb") as file:
            file.write(text_of(made))
            os.fsync(file.fileno())
        os.replace(draft, final)
    finally:
        draft.unlink(missing_ok=True)
    return True


def entry(journal: UUID, number: int, request: UUID, owner: UUID, workspace: UUID, target: UUID, cutoff: str,
          prior: str) -> dict:
    """Say all that a restore needs, also when the backup is older than the source."""
    return {"journal": str(journal), "number": number, "request": str(request), "operation": "delete_source",
            "owner": str(owner), "workspace": str(workspace), "target": str(target), "cutoff": cutoff, "prior": prior}


def add(made: dict, recipient: str) -> str:
    """Seal one entry, then move the checkpoint. A repeat after a crash goes on with the same entry."""
    if not RECIPIENT.fullmatch(recipient):
        raise JournalError("Use the public key of the owner.")
    number = made["number"]
    mark = {"journal": made["journal"], "number": number, "digest": digest(made)}
    with writing():
        _add(made, number, mark, recipient)
    return mark["digest"]


def _add(made: dict, number: int, mark: dict, recipient: str) -> None:
    known, final = latest(), FOLDER / f"{number:012}-{made['request']}.age"
    if known == mark and final.is_file():
        return
    before = known or {"journal": made["journal"], "number": 0, "digest": START}
    if before != {"journal": made["journal"], "number": number - 1, "digest": made["prior"]}:
        raise JournalError("This entry does not follow the newest one.")
    others = [file.name for file in FOLDER.glob("*.age") if int(file.name[:12]) >= number and file != final]
    if others:
        raise JournalError("The journal is ahead of its checkpoint.")
    if not final.is_file():
        draft = FOLDER / f"{uuid4()}.draft"
        try:
            with draft.open("xb") as file:
                _age("-r", recipient, input=text_of(made), stdout=file, stderr=subprocess.DEVNULL, check=True)
                os.fsync(file.fileno())
            with suppress(FileExistsError):
                os.link(draft, final)  # The name appears at once with the whole entry and never replaces one.
        finally:
            draft.unlink(missing_ok=True)
    secret_store.save(LATEST, json.dumps(mark).encode())


def read(key_file: Path, trusted: dict | None) -> list[dict]:
    """Open every entry and prove that none is missing, changed or newer than the trusted checkpoint."""
    if trusted is None:
        raise JournalError("There is no checkpoint to compare with.")
    entries, prior = [], START
    for number, file in enumerate(sorted(FOLDER.glob("*.age")), 1):
        opened = _age("-d", "-i", key_file, file, capture_output=True)
        if opened.returncode:
            raise JournalError(f"Entry {number} cannot be opened.")
        found, name = json.loads(opened.stdout), NAME.fullmatch(file.name)
        if not name or (found["journal"], found["number"], found["request"], found["prior"]) != (
                trusted["journal"], number, name[2], prior) or int(name[1]) != number:
            raise JournalError(f"Entry {number} does not follow the one before.")
        entries.append(found)
        prior = digest(found)
    if (len(entries), prior) != (trusted["number"], trusted["digest"]):
        raise JournalError("The journal does not end at its checkpoint.")
    return entries
