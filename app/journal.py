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


FOLDER = LOCAL / "journal"
LATEST = "journal/latest"  # The newest entry, kept by Windows and not beside the journal.
COPY = "journal.json"
START = "0" * 64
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


def zero(journal: UUID) -> dict:
    """Say that this journal has begun and has no entry."""
    return {"journal": str(journal), "number": 0, "digest": START}


def _copied() -> dict | None:
    place = os.environ.get("PIP_CHECKPOINT_FOLDER")
    return json.loads((Path(place) / COPY).read_bytes()) if place and (Path(place) / COPY).exists() else None


def start(keep) -> None:
    """Begin the journal, once, at the first setup. Nothing else may write a zero, so a lost checkpoint stays lost.

    keep(None) gives the ID that the database has. keep(an ID) stores it there when it has none.
    """
    with writing():
        known, kept = latest(), keep(None)
        if kept and (known is None or known["journal"] != str(kept)):
            raise JournalError("The journal has begun, but its checkpoint is not on this laptop.")
        if not kept:
            # A crash can leave a zero that the database does not have yet. It is used then.
            if known and known["number"] or any(FOLDER.glob("*.age")) or _copied() not in (None, known):
                raise JournalError("There is an earlier journal. Move it and its copy away before a new start.")
            known = known or zero(uuid4())
            secret_store.save(LATEST, text_of(known))
            if str(keep(UUID(known["journal"]))) != known["journal"]:
                raise JournalError("Another setup has begun the journal.")
    publish()


def writing():
    """Hold the end of the journal still. Whoever moves it, or copies it, does that in here."""
    private_folder(FOLDER, "*.age")
    return secret_store.alone(LATEST)


def _whole(number: int) -> None:
    """Refuse a folder without every entry up to this one. A lost entry or another folder would end every restore.

    Only the owner's key proves what is in them. The restore does that.
    """
    names = [NAME.fullmatch(file.name) for file in sorted(FOLDER.glob("*.age"))]
    if [name and int(name[1]) for name in names][:number] != list(range(1, number + 1)):
        raise JournalError("The journal on this laptop has not every entry up to its checkpoint.")


def publish() -> None:
    """Copy the checkpoint to the other disk. The copy there never goes back or changes to another journal."""
    with writing():
        made, known = latest(), _copied()
        if made is None:
            raise JournalError("The checkpoint of the journal is missing.")
        if known and known != made and (
                known["journal"] != made["journal"] or known["number"] >= made["number"]):
            raise JournalError("The copy on the other disk is newer, or it belongs to another journal.")
        _whole(made["number"])
        copy_out(COPY, made)


def copy_out(name: str, made: dict) -> None:
    """Keep what a restore trusts in a folder on another disk too, when one is set.

    It is not secret, but nobody else may change it.
    """
    place = os.environ.get("PIP_CHECKPOINT_FOLDER")
    if not place:
        return
    private_folder(Path(place), "*.json")
    final, draft = Path(place) / name, Path(place) / f"{uuid4()}.draft"
    try:
        with draft.open("xb") as file:
            file.write(text_of(made))
            os.fsync(file.fileno())
        os.replace(draft, final)
    finally:
        draft.unlink(missing_ok=True)


def entry(journal: UUID, number: int, request: UUID, owner: UUID, workspace: UUID, target: UUID, cutoff: str,
          prior: str) -> dict:
    """Say all that a restore needs, also when the backup is older than the source."""
    return {"journal": str(journal), "number": number, "request": str(request), "operation": "delete_source",
            "owner": str(owner), "workspace": str(workspace), "target": str(target), "cutoff": cutoff, "prior": prior}


def add(made: dict, recipient: str) -> None:
    """Seal one entry, then move the checkpoint. A repeat after a crash goes on with the same entry."""
    if not RECIPIENT.fullmatch(recipient):
        raise JournalError("Use the public key of the owner.")
    number, final = made["number"], FOLDER / f"{made['number']:012}-{made['request']}.age"
    mark = {"journal": made["journal"], "number": number, "digest": digest(made)}
    with writing():
        known = latest()
        if known == mark and final.is_file():
            return _whole(number)
        if known is None:
            raise JournalError("The checkpoint of the journal is missing.")
        if known != {"journal": made["journal"], "number": number - 1, "digest": made["prior"]}:
            raise JournalError("This entry does not follow the newest one.")
        _whole(number - 1)
        if any(int(file.name[:12]) >= number and file != final for file in FOLDER.glob("*.age")):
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
        secret_store.save(LATEST, text_of(mark))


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
