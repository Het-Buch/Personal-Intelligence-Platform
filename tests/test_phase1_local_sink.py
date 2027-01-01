"""A made-up notice that was erased stays erased, whoever comes later."""

from uuid import uuid4

import pytest

from app import local_sink


TEXT = "Made-up private words.\n"


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(local_sink, "FOLDER", tmp_path / "notices")
    return tmp_path / "notices"


@pytest.mark.parametrize("sent", [True, False])
def test_an_erased_notice_cannot_come_back(folder, sent):
    key, other = uuid4(), uuid4()
    assert local_sink.send(other, TEXT) and (not sent or local_sink.send(key, TEXT))
    (folder / f"{key}.{uuid4()}.draft").write_text(TEXT)  # A crash left this.
    for _ in range(2):
        local_sink.erase(key)
        assert not local_sink.send(key, TEXT) and not local_sink.look_up(key, TEXT)
    assert sorted(file.name for file in folder.iterdir()) == sorted([f"{key}.txt", f"{other}.txt"])
    assert (folder / f"{key}.txt").read_text() == local_sink.VOID
    assert (folder / f"{other}.txt").read_text() == TEXT


def test_a_worker_that_is_about_to_send_loses_to_the_erasure(folder, monkeypatch):
    """The erasure lands after the worker has written its draft and before the draft gets its final name."""
    key, link = uuid4(), local_sink.os.link

    def late(*names):
        monkeypatch.setattr(local_sink.os, "link", link)
        with monkeypatch.context() as patch:  # The worker still holds its draft, so only the final name is taken.
            patch.setattr(type(folder), "glob", lambda *_: [])
            local_sink.erase(key)
        link(*names)

    monkeypatch.setattr(local_sink.os, "link", late)
    assert not local_sink.send(key, TEXT)
    assert [file.read_text() for file in folder.iterdir()] == [local_sink.VOID]


def test_a_file_in_use_is_reported_and_erased_later(folder):
    key = uuid4()
    assert local_sink.send(key, TEXT)
    with (folder / f"{key}.txt").open() as held:
        with pytest.raises(OSError):
            local_sink.erase(key)
        assert held.read() == TEXT
    local_sink.erase(key)
    assert [file.read_text() for file in folder.iterdir()] == [local_sink.VOID]
