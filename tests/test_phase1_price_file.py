from decimal import Decimal

import pytest

from app import price_file
from app.price_file import HEADER, MAX_BYTES, MAX_ROWS, FileRefused, read_prices


GOOD = dict(zip(HEADER, (
    "TEST-1", "2026-12-29", "100.10", "101", "99.5", "100.00000001", "0", "INR", "raw",
    "2026-12-29T18:30:00+05:30", "record-1", "1",
)))


def file_with(*rows, header=",".join(HEADER)):
    return "\n".join([header, *(",".join({**GOOD, **row}.values()) for row in rows), ""]).encode()


def test_good_rows_stay_exact():
    rows, refused = read_prices(b"\xef\xbb\xbf" + file_with({}, {"basis": "adjusted:split-1"}))
    assert list(rows) == [2, 3] and not refused
    assert rows[2].close == Decimal("100.00000001")
    assert rows[2].available_at.utcoffset() is not None


@pytest.mark.parametrize(("field", "value"), [
    ("listing_id", "=HYPERLINK(1)"), ("listing_id", "@SUM(A1)"), ("listing_id", ""),
    ("session_date", "2026-02-30"), ("session_date", "20261229"), ("session_date", "1767000000"), ("session_date", "1999-12-31"),
    ("open", "1e2"), ("open", "-100"), ("open", "0"), ("open", "NaN"), ("open", " 100"), ("open", "1" * 17), ("open", "1.123456789"), ("open", "\u0967\u0966\u0966"),
    ("volume", "1.5"), ("volume", "1" * 19), ("volume", "-1"), ("currency", "USD"), ("basis", "split"),
    ("available_at", "2026-12-30T18:30:00"), ("available_at", "9999-12-31T23:59:59-23:59"), ("source_record_id", "a" * 65), ("revision", "0"),
])
def test_bad_value_refuses_only_its_row(field, value):
    rows, refused = read_prices(file_with({field: value}, {}))
    assert list(rows) == [3] and list(refused) == [2]
    assert refused[2].startswith(f"{field} must be ")
    assert not value or value not in refused[2]


def test_row_shape_and_price_range():
    rows, refused = read_prices(file_with({"close": "101.01"}, {"low": "100.2"}, {}) + b"one,two\n")
    assert list(rows) == [4]
    assert refused[2] == refused[3] == "open and close must lie between low and high"
    assert refused[5] == "the line must have 12 values"


@pytest.mark.parametrize("data", [
    b"", file_with({}, header=",".join(HEADER[:-1])),
    file_with({}, header=",".join(HEADER[:-1] + HEADER[:1])), file_with({}, header=",".join(HEADER + ["note"])),
])
def test_unusable_file_is_refused(data):
    with pytest.raises(FileRefused):
        read_prices(data)


def test_file_limits(monkeypatch):
    assert (MAX_BYTES, MAX_ROWS) == (10 * 1024 * 1024, 50_000)
    data = file_with({}, {}) + b"\r\n\n"
    monkeypatch.setattr(price_file, "MAX_BYTES", len(data))
    monkeypatch.setattr(price_file, "MAX_ROWS", 2)
    rows, refused = read_prices(data)
    assert list(rows) == [2, 3] and not refused
    with pytest.raises(FileRefused, match="larger than 10 MiB"):
        read_prices(data + b"\n")
    monkeypatch.setattr(price_file, "MAX_ROWS", 1)
    with pytest.raises(FileRefused, match="more than 50,000 rows"):
        read_prices(data)


@pytest.mark.parametrize(("data", "message"), [
    (file_with({}) + b"\xff\n", "not a UTF-8 CSV file"),
    (file_with({}) + b'"open quote\n' + file_with({}), "Line 3 "),
    (file_with({}, {"listing_id": '"TEST\n-1"'}, {}), "Line 3 "),
])
def test_damage_names_the_line_where_it_starts(data, message):
    with pytest.raises(FileRefused, match=message):
        read_prices(data)
