import re
import subprocess
import sys
from unicodedata import normalize
from urllib.parse import parse_qs, unquote, urlsplit
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
import pytest
import segno
from win32ctypes.pywin32 import pywintypes

from app import credentials, secret_store


RFC_SECRET = b"12345678901234567890"


# RFC 6238 appendix B, SHA-1. A six-digit code is the end of the published eight digits.
@pytest.mark.parametrize(("now", "published"), [
    (59, "94287082"), (1111111109, "07081804"), (1111111111, "14050471"),
    (1234567890, "89005924"), (2000000000, "69279037"), (20000000000, "65353130"),
])
def test_authenticator_code_matches_rfc_6238(now, published):
    assert credentials.proved_step(RFC_SECRET, published[-6:], now) == now // 30


def test_only_the_current_and_previous_steps_are_accepted():
    code = "287082"  # Step 1, from 30 up to 60 seconds.
    assert [credentials.proved_step(RFC_SECRET, code, now) for now in (29.9, 30, 59.9, 60, 89.9, 90)] == [
        None, 1, 1, 1, 1, None,
    ]
    for wrong in ("", "28708", "2870820", "287083", "２８７０８２", "28708\ud800"):
        assert credentials.proved_step(RFC_SECRET, wrong, 59) is None


def test_password_rules_and_verification(monkeypatch):
    with pytest.raises(ValueError) as refused:
        credentials.hash_password("fourteen marks")
    assert "fourteen marks" not in str(refused.value)

    stored = credentials.hash_password("caf\u00e9 fifteen ok")
    assert stored.startswith("$argon2id$v=19$m=65536,t=3,p=1$") and stored != credentials.hash_password("caf\u00e9 fifteen ok")
    assert credentials.verify_password(stored, "cafe\u0301 fifteen ok")
    assert not credentials.verify_password(stored, "caf\u00e9 fifteen OK")

    monkeypatch.setattr(credentials, "_DECOY", stored)
    assert not credentials.verify_password(None, "caf\u00e9 fifteen ok")


def test_recovery_codes():
    codes = credentials.new_recovery_codes()
    assert len(set(codes)) == 10
    assert all(re.fullmatch(r"([2-9B-DF-HJKMNP-TV-Z]{5}-?){3}", code) for code in codes)
    typed = codes[0].lower().replace("-", " \u2013") + "\n"
    stored = credentials.hash_password(credentials.plain_recovery_code(codes[0]))
    assert credentials.verify_password(stored, credentials.plain_recovery_code(typed))
    assert not credentials.verify_password(stored, credentials.plain_recovery_code(codes[1]))


@pytest.mark.parametrize(("address", "login"), [
    ("Owner.One@Gmail.com", "ownerone@gmail.com"),
    ("owner1@gmail.com", "owner1@gmail.com"),
    ("a" * 64 + "@gmail.com", "a" * 64 + "@gmail.com"),
])
def test_one_login_name_for_each_mailbox(address, login):
    assert credentials.login_name(address) == login


@pytest.mark.parametrize("address", [
    "owner+shop@gmail.com", "owner-shop@gmail.com", "owner_1@gmail.com", "owner@outlook.com", "owner@yahoo.com", "owner@rediffmail.com", "owner@mail.gmail.com", "owner@gmail.com.example",
    "owner@tempmail.example", "owner..one@gmail.com", ".owner@gmail.com", "owner@gmail.com\n", " owner@gmail.com",
    "\u043ewner@gmail.com", "\u212aeeper@gmail.com", "@gmail.com", "owner", "a" * 65 + "@gmail.com", "owner@gmailxcom",
])
def test_aliases_and_other_mail_services_are_refused(address):
    with pytest.raises(ValueError) as refused:
        credentials.login_name(address)
    assert address not in str(refused.value)


@pytest.mark.parametrize("password", ["\u0344" * 520, "a" * 1025, "a" * 4097, "a" * 14, "fifteen marks ok \ud800"])
def test_unusable_password_is_refused_before_any_work(monkeypatch, password):
    monkeypatch.setattr(credentials, "_hasher", None)
    assert not credentials.verify_password(None, password)
    with pytest.raises(ValueError, match="^Use a password of 15 to 1,024 ordinary characters.$"):
        credentials.hash_password(password)


def test_every_spelling_of_a_long_password_works():
    composed = "\u1f82" * 1024
    stored = credentials.hash_password(composed)
    assert len(normalize("NFD", composed)) == 4096
    assert credentials.verify_password(stored, normalize("NFD", composed))


def test_only_the_approved_cost_is_ever_run(caplog):
    password = "fifteen marks ok"
    stored = credentials.hash_password(password)
    costly = PasswordHasher(time_cost=3, memory_cost=72 * 1024, parallelism=1).hash(password)
    damaged = stored[:-43] + "!" * 43
    accented = stored[:-43] + "\u00e9" + stored[-42:]
    two_costs = stored.replace("m=65536", "m=99999999,m=65536")
    odd_ending = stored[:-1] + "B"
    for bad in (costly, damaged, accented, two_costs, odd_ending, stored[:-1], stored.replace("argon2id", "argon2i"), "garbage"):
        caplog.clear()
        assert not credentials.verify_password(bad, password)
        assert "stored password hash" in caplog.text and bad not in caplog.text
    assert credentials.verify_password(stored, password)


def test_unapproved_hash_is_replaced_before_the_check(monkeypatch):
    costly = PasswordHasher(time_cost=3, memory_cost=72 * 1024, parallelism=1).hash("fifteen marks ok")
    odd_ending = credentials.hash_password("fifteen marks ok")[:-1] + "B"
    checked = []

    class Hasher:
        def verify(self, stored, password):
            checked.append(stored)

    monkeypatch.setattr(credentials, "_hasher", Hasher())
    for bad in (costly, odd_ending):
        assert not credentials.verify_password(bad, "fifteen marks ok")
    assert checked == [credentials._DECOY] * 2


def test_a_failed_check_is_not_read_as_a_wrong_password(monkeypatch):
    class Hasher:
        def verify(self, stored, password):
            raise VerificationError("Memory allocation error")

    monkeypatch.setattr(credentials, "_hasher", Hasher())
    with pytest.raises(VerificationError):
        credentials.verify_password(None, "fifteen marks ok")
    assert not credentials._one_check.locked()


def test_unknown_account_costs_one_full_check(monkeypatch):
    checked = []

    class Hasher:
        def verify(self, stored, password):
            assert credentials._one_check.locked()
            checked.append(stored)

    monkeypatch.setattr(credentials, "_hasher", Hasher())
    assert not credentials.verify_password(None, "fifteen marks ok")
    assert checked == [credentials._DECOY]


@pytest.mark.parametrize("password", ["passwordpassword", "PasswordPassword", "123456789012345", "qwertyuiopasdfghjkl"])
def test_common_password_is_refused_without_repeating_it(monkeypatch, password):
    monkeypatch.setattr(credentials, "_hasher", None)
    with pytest.raises(ValueError, match="common passwords") as refused:
        credentials.hash_password(password)
    assert password not in str(refused.value)


def test_common_password_list_holds_only_digests():
    lines = credentials.COMMON_PASSWORDS.read_text(encoding="ascii").splitlines()
    digests = [line for line in lines if not line.startswith("#")]
    assert len(set(digests)) == len(digests) >= 3000
    assert all(re.fullmatch("[0-9a-f]{16}", digest) for digest in digests)


def test_authenticator_address_and_qr():
    address = credentials.authenticator_address("ownerone@gmail.com", RFC_SECRET)
    parts = urlsplit(address)
    assert (parts.scheme, parts.netloc, unquote(parts.path)) == (
        "otpauth", "totp", "/Personal Intelligence Platform:ownerone@gmail.com")
    assert parse_qs(parts.query) == {
        "secret": ["GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"], "issuer": ["Personal Intelligence Platform"]}

    # Read the drawing back, two rows to a line. Light marks are drawn, so it needs a dark background.
    drawn = []
    for line in credentials.qr_drawing(address).splitlines():
        assert line.startswith("\x1b[97;40m") and line.endswith("\x1b[0m")
        marks = line.removeprefix("\x1b[97;40m").removesuffix("\x1b[0m")
        drawn += [[mark not in light for mark in marks] for light in ("\u2588\u2580", "\u2588\u2584")]
    expected = [[bool(cell) for cell in row] for row in segno.make(address, micro=False).matrix_iter(border=4)]
    assert drawn[:len(expected)] == expected


@pytest.fixture
def secret_name(monkeypatch):
    monkeypatch.setattr(secret_store, "PREFIX", "PIP test")
    name = f"authenticator/{uuid4()}"
    yield name
    secret_store.remove(name)


def test_secret_store_keeps_replaces_and_removes(secret_name):
    with pytest.raises(LookupError):
        secret_store.load(secret_name)
    for secret in (bytes(range(20)), b"\x00" * 32):
        secret_store.save(secret_name, secret)
        assert secret_store.load(secret_name) == secret
    secret_store.remove(secret_name)
    secret_store.remove(secret_name)
    with pytest.raises(LookupError) as missing:
        secret_store.load(secret_name)
    assert secret_name not in str(missing.value)


def test_secret_store_reports_other_failures(monkeypatch):
    def refuse(*_):
        raise pywintypes.error(5, "CredRead", "Access is denied")

    monkeypatch.setattr(secret_store.win32cred, "CredRead", refuse)
    monkeypatch.setattr(secret_store.win32cred, "CredDelete", refuse)
    for call in (secret_store.load, secret_store.remove):
        with pytest.raises(pywintypes.error, match="Access is denied"):
            call("authenticator/any")


@pytest.mark.parametrize("arguments", [[], ["secret"], ["other"]])
def test_setup_runs_only_in_a_real_terminal(arguments):
    piped = subprocess.run([sys.executable, "-m", "app.setup", *arguments], input="", capture_output=True, text=True, timeout=30)
    assert piped.returncode == 1 and piped.stdout == ""
    assert piped.stderr.strip() == "Run setup in your own terminal window."
