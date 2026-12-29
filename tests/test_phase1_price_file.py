from decimal import Decimal

import pytest

from app.price_file import HEADER, MAX_BYTES, FileRefused, read_prices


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
    ("session_date", "2026-02-30"), ("session_date", "20261229"), ("session_date", "1767000000"),
    ("open", "1e2"), ("open", "-100"), ("open", "0"), ("open", "NaN"), ("open", " 100"), ("open", "\u0967\u0966\u0966"),
    ("volume", "1.5"), ("volume", "-1"), ("currency", "USD"), ("basis", "split"),
    ("available_at", "2026-12-30T18:30:00"), ("source_record_id", "a" * 65), ("revision", "0"),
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
    b"", b"PK\x03\x04\xff\xfe", file_with({}, header=",".join(HEADER[:-1])),
    file_with({}, header=",".join(HEADER[:-1] + HEADER[:1])), file_with({}, header=",".join(HEADER + ["note"])),
    file_with() + b'"open quote', b"x" * (MAX_BYTES + 1), file_with({}) + b"x\n" * 50_000,
])
def test_unusable_file_is_refused(data):
    with pytest.raises(FileRefused):
        read_prices(data)
