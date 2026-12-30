"""Read an `eod-v1` price file without trusting anything in it."""

import csv
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal
import io
import re
import time
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, BeforeValidator, Field, ValidationError, model_validator


MAX_BYTES = 10 * 1024 * 1024
MAX_ROWS = 50_000
MAX_SECONDS = 60
INDIA = timezone(timedelta(hours=5, minutes=30))


class FileRefused(ValueError):
    """The whole file is refused. The message is safe to show and holds no file content."""


def _shape(pattern: str) -> BeforeValidator:
    """Check the exact text first, because the typed parsers accept looser forms."""
    whole = re.compile(pattern).fullmatch

    def check(text: str) -> str:
        if not whole(text):
            raise ValueError("unexpected form")
        return text
    return BeforeValidator(check)


Code = Annotated[
    str, _shape(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,63}"),
    Field(description="1 to 64 letters, digits, dots, colons, underscores or hyphens"),
]
Price = Annotated[
    Decimal, _shape(r"[0-9]{1,16}(\.[0-9]{1,8})?"),
    Field(gt=0, description="an exact price above zero, such as 123.45"),
]


class PriceRow(BaseModel):
    listing_id: Code
    session_date: Annotated[date, _shape(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}")] = Field(description="a real date, YYYY-MM-DD")
    open: Price
    high: Price
    low: Price
    close: Price
    volume: Annotated[int, _shape(r"[0-9]{1,18}")] = Field(description="a whole number, 0 or more")
    currency: Literal["INR"] = Field(description="INR")
    basis: Annotated[str, _shape(r"raw|adjusted:[A-Za-z0-9._-]{1,40}")] = Field(description="raw or adjusted:name")
    available_at: Annotated[
        AwareDatetime, _shape(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(Z|[+-][0-9]{2}:[0-9]{2})")
    ] = Field(description="a time with its zone, such as 2026-12-29T18:30:00+05:30")
    source_record_id: Code
    revision: Annotated[int, _shape(r"[1-9][0-9]{0,8}")] = Field(description="a whole number, 1 or more")

    @model_validator(mode="after")
    def check_range(self):
        if not self.low <= min(self.open, self.close) <= max(self.open, self.close) <= self.high:
            raise ValueError("open and close must lie between low and high")
        if self.available_at > datetime.now(UTC):
            raise ValueError("available_at must not be in the future")
        if self.available_at.astimezone(INDIA).date() < self.session_date:
            raise ValueError("available_at must not be before the session date")
        return self

    def canonical(self) -> dict:
        """Write equal prices and equal moments in one way, so that a repeated row compares as equal."""
        prices = {name: format(getattr(self, name).normalize(), "f") for name in ("open", "high", "low", "close")}
        moment = self.available_at.astimezone(UTC).isoformat()
        return {**dict(self), **prices, "session_date": self.session_date.isoformat(), "available_at": moment}


HEADER = list(PriceRow.model_fields)


def reason_for(error: ValidationError) -> str:
    """Name the fields to fix. Never repeat what the file said."""
    errors = error.errors(include_input=False)
    fields = [str(item["loc"][0]) for item in errors if item["loc"]]
    if not fields:
        return str(errors[0]["ctx"]["error"])
    return "; ".join(f"{name} must be {PriceRow.model_fields[name].description}" for name in fields)


def read_prices(data: bytes) -> tuple[dict[int, PriceRow], dict[int, str]]:
    """Return the good rows and the refused rows with reasons, both by line number."""
    if len(data) > MAX_BYTES:
        raise FileRefused("The file is larger than 10 MiB.")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise FileRefused("The file is not a UTF-8 CSV file.") from None
    rows, refused, line = {}, {}, 1
    deadline = time.monotonic() + MAX_SECONDS
    lines = csv.reader(io.StringIO(text, newline=""), strict=True)
    try:
        if next(lines, None) != HEADER:
            raise FileRefused("The first line must be exactly: " + ",".join(HEADER))
        line = 2
        for cells in lines:
            # No valid value holds a line break. Without this check a stray quote hides good rows.
            if lines.line_num != line:
                raise FileRefused(f"Line {line} has a quoted value that runs past the end of the line.")
            line += 1
            if time.monotonic() > deadline:
                raise FileRefused("The file takes too long to read.")
            if not cells:
                continue
            if len(rows) + len(refused) == MAX_ROWS:
                raise FileRefused("The file has more than 50,000 rows.")
            if len(cells) != len(HEADER):
                refused[lines.line_num] = f"the line must have {len(HEADER)} values"
                continue
            try:
                rows[lines.line_num] = PriceRow.model_validate(dict(zip(HEADER, cells)))
            except ValidationError as error:
                refused[lines.line_num] = reason_for(error)
    except csv.Error:
        raise FileRefused(f"Line {line} is not valid CSV.") from None
    return rows, refused
