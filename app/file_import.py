"""Import a price file: read it into a preview, let the owner correct it, then keep its rows once."""

from contextlib import contextmanager
from hashlib import sha256
import json
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, Query, Request
from pydantic import Field, ValidationError, create_model

from app.price_file import HEADER, FileRefused, PriceRow, read_prices, reason_for
from app.sign_in import SESSION, Body, Refused, count_use, owner_scope, result_answer, with_page_token


router = APIRouter(prefix="/v1/imports")
page_token = Depends(with_page_token(SESSION))
IMPORTS_A_MINUTE = 3
PAGE_ROWS = 100
PURPOSE, DOMAIN, PARSER = "daily_prices", "market", "eod-v1.1"
REASONS = {
    "duplicate": "The same row is already kept or is on an earlier line.",
    "conflict": "Another line or an earlier import disagrees with this row, or has a newer revision.",
}

# These statements are joined only from the fixed text in this file. Every value is a bound parameter.
# The current row of each line. A record and the price it describes belong together: one record ID for each
# listing, basis and session. Neither part of the subject can hold the bar between them.
LATEST = """
    WITH latest AS (
        SELECT DISTINCT ON (row_no) id, row_no, revision, state, reason, proposed, receipt_id,
               proposed->>'source_record_id' COLLATE "C" AS item,
               (proposed->>'revision')::bigint AS item_revision,
               ((proposed->>'listing_id') || '|' || (proposed->>'basis')) COLLATE "C" AS subject,
               (proposed->>'session_date')::date::timestamp AT TIME ZONE 'Asia/Kolkata' AS effective
        FROM ingest.preview_row WHERE batch_id = %(id)s
        ORDER BY row_no, revision DESC
    )"""
# The newest kept revision of each record of this source. A kept record always stays with one price.
# ponytail: reads all kept prices of the source once for each use; limit it to the file's dates if that gets slow.
NEWEST = """, newest AS (
        SELECT DISTINCT ON (source_item) source_item, id AS newest_id, revision AS newest_revision,
               subject_key AS kept_subject, effective_at AS kept_effective
        FROM evidence.observation WHERE source_id = %(source_id)s
        ORDER BY source_item, revision DESC
    )"""
# What each line means now. It is worked out on every use, because another import can change the answer.
PREVIEW = LATEST + NEWEST + """, preview AS (
        SELECT l.*, CASE
            WHEN receipt_id IS NOT NULL THEN 'committed'
            WHEN state <> 'proposed' THEN state
            WHEN same.payload = proposed THEN 'duplicate'
            WHEN newest.newest_revision >= item_revision
            OR (newest.kept_subject, newest.kept_effective) <> (subject, effective)
            OR price.source_item <> item
            OR min(subject || effective::text) OVER same_item <> max(subject || effective::text) OVER same_item
            OR min(item) OVER same_price <> max(item) OVER same_price
            OR min(proposed::text) OVER same_revision <> max(proposed::text) OVER same_revision THEN 'conflict'
            WHEN row_number() OVER (same_revision ORDER BY row_no) > 1 THEN 'duplicate'
            ELSE 'ready' END AS status
        FROM latest AS l
        LEFT JOIN newest ON newest.source_item = item
        LEFT JOIN evidence.observation AS same
            ON same.source_id = %(source_id)s AND same.source_item = item AND same.revision = item_revision
        LEFT JOIN newest AS price ON price.kept_subject = subject AND price.kept_effective = effective
        WINDOW same_item AS (PARTITION BY state, item), same_price AS (PARTITION BY state, subject, effective),
               same_revision AS (PARTITION BY state, item, item_revision)
    )"""  # nosec B608

Row = Annotated[int, Field(ge=1, le=2_000_000_000)]
Values = create_model("Values", __base__=Body, **{name: (str, Field(max_length=200)) for name in HEADER})


class Change(Body):
    row: Row
    values: Values | None  # Null leaves the line out.


class Correction(Body):
    changes: list[Change] = Field(min_length=1, max_length=100)


class Confirmation(Body):
    preview_revision: Annotated[int, Field(ge=1, lt=2**63)]


@contextmanager
def import_scope(request: Request, counted: bool = True):
    """Open the owner's scope for work on many rows."""
    with owner_scope(request, counted) as connection:
        # PostgreSQL expects few rows here and would compare every line with every kept price. Match them by hash.
        connection.exec_driver_sql("SET LOCAL enable_nestloop = off")
        # The largest file is sorted several times. With the usual 4 MB each sort goes through the disk.
        connection.exec_driver_sql("SET LOCAL work_mem = '64MB'")
        yield connection


def _missing() -> Refused:
    return Refused(404, "not_available", "This is not available.")


def _changed(status: int = 409) -> Refused:
    return Refused(status, "preview_changed", "This preview has changed. Load it again.", retryable=True)


def _key_used() -> Refused:
    return Refused(409, "key_used", "This key belongs to another confirmation. Use a new one.")


def _rights_changed() -> Refused:
    return Refused(403, "source_not_allowed", "The rights of this source changed. Import the file again.")


def _row(connection, statement: str, values: dict) -> dict:
    """Return the one row, or the same answer for an unknown record and one of another owner."""
    row = connection.exec_driver_sql(statement, values).mappings().one_or_none()
    if row is None:
        raise _missing()
    return dict(row)


def _source(connection, source_id: UUID, lock: str = "") -> dict:
    """Return the source only while its use is allowed. The clock is read after the wait for a lock, not before."""
    if lock:
        connection.exec_driver_sql("SELECT FROM ingest.source WHERE id = %s " + lock, (source_id,))  # nosec B608
    source = _row(connection, """
        SELECT workspace_id, rights_revision, rights_state = 'confirmed' AND purpose = %(purpose)s
            AND COALESCE(review_due_at > clock_timestamp(), true) AS allowed
        FROM ingest.source WHERE id = %(id)s
    """, {"id": source_id, "purpose": PURPOSE})
    if not source["allowed"]:
        raise Refused(403, "source_not_allowed", "This source may not be used for prices now.")
    return source


def _batch(connection, import_id: UUID, lock: bool = False) -> dict:
    """Return the import. With a lock, take the source first, so that two imports of one source take turns."""
    read = ("SELECT id, source_id, rights_revision, preview_revision, state FROM ingest.batch AS b WHERE id = %(id)s "
            "AND EXISTS (SELECT FROM ingest.source AS s WHERE s.id = b.source_id AND s.rights_state <> 'deleted')")
    batch = _row(connection, read, {"id": import_id})
    if lock:
        source = _source(connection, batch["source_id"], "FOR NO KEY UPDATE")
        if source["rights_revision"] != batch["rights_revision"]:
            raise _rights_changed()
        batch = _row(connection, read + " FOR UPDATE", {"id": import_id})
    return batch


def _add_rows(connection, batch_id: UUID, rows: list[tuple]) -> None:
    """Store the rows at the current preview revision. Each is a line, a state, a reason and its values."""
    names = "row_no", "state", "reason", "proposed"
    connection.exec_driver_sql("""
        INSERT INTO ingest.preview_row
            (owner_id, workspace_id, batch_id, row_no, revision, state, reason, proposed)
        SELECT b.owner_id, b.workspace_id, b.id, r.row_no, b.preview_revision, r.state, r.reason, r.proposed
        FROM ingest.batch AS b,
             jsonb_to_recordset(%(rows)s::jsonb) AS r (row_no integer, state text, reason text, proposed jsonb)
        WHERE b.id = %(id)s
    """, {"id": batch_id, "rows": json.dumps([dict(zip(names, row)) for row in rows])})


def _audit(connection, request: Request, use_case: str, batch_id: UUID) -> None:
    connection.exec_driver_sql("""
        INSERT INTO runtime.audit_event (id, correlation_id, use_case, target_token, outcome)
        VALUES (%s, %s, %s, %s, 'allowed')
    """, (uuid4(), request.state.request_id, use_case, batch_id))


def _summary(connection, batch: dict, state: str | None = None, line: int = 0, limit: int = 0) -> dict:
    """Return the import with one page of rows. One statement reads it all, so no part can be from a later change."""
    found = connection.exec_driver_sql(PREVIEW + """
        SELECT b.state, b.preview_revision,
            (SELECT jsonb_object_agg(status, amount)
             FROM (SELECT status, count(*) AS amount FROM preview GROUP BY status) AS one) AS counts,
            (SELECT jsonb_agg(page ORDER BY row_no) FROM (
                SELECT row_no, status, reason, proposed FROM preview
                WHERE row_no > %(line)s AND (%(status)s::text IS NULL OR status = %(status)s)
                ORDER BY row_no LIMIT %(limit)s) AS page) AS rows,
            (SELECT jsonb_build_object('id', id, 'preview_revision', preview_revision,
                                       'committed_count', committed_count, 'confirmed_at', confirmed_at,
                                       'job_id', job_id)
             FROM ingest.receipt WHERE batch_id = b.id) AS receipt
        FROM ingest.batch AS b WHERE b.id = %(id)s
    """, {**batch, "status": state, "line": line, "limit": limit}).mappings().one()  # nosec B608
    counts = dict.fromkeys(("ready", "duplicate", "conflict", "refused", "left_out", "committed"), 0)
    return {"import_id": str(batch["id"]), **found, "counts": counts | found["counts"], "rows": found["rows"] or []}


def _answer(request: Request, summary: dict, status: int = 200):
    return result_answer(request, summary, status_code=status, headers={"ETag": f'"{summary["preview_revision"]}"'})


def _finish(connection, batch: dict) -> dict:
    """Answer with the import, after its last write. Rights that ended during the work undo all of it."""
    summary = _summary(connection, batch)
    del summary["rows"]
    if _source(connection, batch["source_id"], "FOR SHARE")["rights_revision"] != batch["rights_revision"]:
        raise _rights_changed()
    return summary


def may_import(request: Request, source: UUID, schema: Literal["eod-v1"]) -> UUID:
    """Check the session, the rights and the limit before the file itself is read."""
    with import_scope(request) as connection:
        count_use(b"import:" + _source(connection, source)["workspace_id"].bytes, IMPORTS_A_MINUTE)
    return source


async def csv_file(request: Request) -> bytes:
    if request.headers.get("content-type", "").partition(";")[0].strip().lower() != "text/csv":
        raise Refused(415, "csv_needed", "Send a CSV file.")
    return await request.body()


@router.post("", dependencies=[page_token])
def create_import(request: Request, source: UUID = Depends(may_import), data: bytes = Depends(csv_file)):
    """Read the file into a preview. Nothing is kept as evidence yet, and the file itself is not stored."""
    try:
        good, refused = read_prices(data)
    except FileRefused as error:
        raise Refused(422, "file_refused", str(error)) from None
    rows = [(line, "proposed", None, row.canonical()) for line, row in good.items()]
    rows += [(line, "refused", reason, {}) for line, reason in refused.items()]
    if not rows:
        raise Refused(422, "file_refused", "The file has no rows.")
    with import_scope(request, counted=False) as connection:  # may_import has counted this request.
        batch = _row(connection, """
            INSERT INTO ingest.batch (source_id, rights_revision, input_hash, domain, schema_version, parser_version)
            VALUES (%(source)s, %(rights)s, %(hash)s, %(domain)s, 'eod-v1', %(parser)s)
            RETURNING id, source_id, rights_revision, preview_revision, state
        """, {"source": source, "rights": _source(connection, source)["rights_revision"],
              "hash": sha256(data).digest(), "domain": DOMAIN, "parser": PARSER})
        _add_rows(connection, batch["id"], rows)
        _audit(connection, request, "ingest.preview", batch["id"])
        summary = _finish(connection, batch)
    return _answer(request, summary, 201)


@router.get("/{import_id}")
def read_import(
    request: Request, import_id: UUID,
    state: Literal["ready", "duplicate", "conflict", "refused", "left_out", "committed"] | None = None,
    after: Annotated[str | None, Query(pattern="^[0-9]{1,18}-[0-9]{1,9}$")] = None,
):
    """Return the counts and one page of rows. A page of an earlier revision is refused."""
    with import_scope(request) as connection:
        batch = _batch(connection, import_id)
        revision, line = map(int, after.split("-")) if after else (None, 0)
        summary = _summary(connection, batch, state, line, PAGE_ROWS + 1)
    if revision not in (None, summary["preview_revision"]):
        raise _changed()
    found = summary["rows"]
    summary["rows"] = [{"row": row["row_no"], "state": row["status"], "values": row["proposed"] or None,
                        "reason": row["reason"] or REASONS.get(row["status"])} for row in found[:PAGE_ROWS]]
    more = f"{summary['preview_revision']}-{found[PAGE_ROWS - 1]['row_no']}" if len(found) > PAGE_ROWS else None
    return _answer(request, {**summary, "next": more})


@router.patch("/{import_id}/preview", dependencies=[page_token])
def correct_import(body: Correction, request: Request, import_id: UUID,
                   if_match: Annotated[str | None, Header()] = None):
    """Replace or leave out lines. Every change makes a new preview revision."""
    if if_match is None:
        raise Refused(428, "tag_needed", "Say which preview this change is for.")
    rows, lines = [], [change.row for change in body.changes]
    if len(set(lines)) != len(lines):
        raise Refused(422, "invalid", "Change each line once.", fields=["row"])
    for change in body.changes:
        try:
            values = change.values and PriceRow.model_validate(change.values.model_dump()).canonical()
        except ValidationError as error:
            raise Refused(422, "invalid", f"Line {change.row}: {reason_for(error)}.", fields=["values"]) from None
        rows.append((change.row, "proposed" if values else "left_out", None, values or {}))
    with import_scope(request) as connection:
        batch = _batch(connection, import_id, lock=True)
        if batch["state"] != "preview" or if_match != f'"{batch["preview_revision"]}"':
            raise _changed(412)
        known = connection.exec_driver_sql("""
            SELECT count(DISTINCT row_no) FROM ingest.preview_row WHERE batch_id = %s AND row_no = ANY(%s)
        """, (import_id, lines)).scalar_one()
        if known != len(lines):
            raise Refused(422, "invalid", "This import has no such line.", fields=["row"])
        batch["preview_revision"] += 1
        connection.exec_driver_sql("""
            UPDATE ingest.batch SET preview_revision = %(preview_revision)s WHERE id = %(id)s
        """, batch)
        _add_rows(connection, import_id, rows)
        _audit(connection, request, "ingest.correct", import_id)
        summary = _finish(connection, batch)
    return _answer(request, summary)


@router.post("/{import_id}/confirm", dependencies=[page_token])
def confirm_import(body: Confirmation, request: Request, import_id: UUID,
                   key: Annotated[str | None, Header(alias="Idempotency-Key", pattern="^[A-Za-z0-9_-]{16,64}$")] = None):
    """Keep the ready rows as evidence, once. Asking again returns the same receipt."""
    if key is None:
        raise Refused(428, "key_needed", "Send a key for this confirmation, so that a repeat is safe.")
    digest = sha256(f"{import_id}/{body.preview_revision}".encode()).digest()
    with import_scope(request) as connection:
        batch = _batch(connection, import_id, lock=True)
        used = connection.exec_driver_sql("""
            SELECT request_digest FROM runtime.mutation_key WHERE operation = 'ingest.confirm' AND client_key = %s
        """, (key,)).scalar_one_or_none()
        if used not in (None, digest):
            raise _key_used()
        if body.preview_revision != batch["preview_revision"]:
            raise _changed()
        new = batch["state"] == "preview"
        receipt = _keep(connection, batch) if new else connection.exec_driver_sql(
            "SELECT id FROM ingest.receipt WHERE batch_id = %s", (import_id,)).scalar_one()
        # A key belongs to one receipt from its first use on, also when the receipt is older than the key. Another
        # confirmation can take the key while this one works. Then all of this is undone.
        if used is None and connection.exec_driver_sql("""
            INSERT INTO runtime.mutation_key (operation, client_key, request_digest, receipt_ref, response_kind)
            VALUES ('ingest.confirm', %s, %s, %s, 'ingest.receipt') ON CONFLICT DO NOTHING
        """, (key, digest, receipt)).rowcount != 1:
            raise _key_used()
        if new:
            _audit(connection, request, "ingest.confirm", import_id)
        summary = _finish(connection, batch)
    return _answer(request, summary, 201)


def _keep(connection, batch: dict) -> UUID:
    """Write the receipt and its job, use up the ready rows and add their evidence. The locks are already held."""
    found = connection.exec_driver_sql(PREVIEW + """
        SELECT count(*) FILTER (WHERE status IN ('refused', 'conflict')) AS open,
               count(*) FILTER (WHERE status = 'ready') AS amount,
               sha256(convert_to(COALESCE(string_agg(row_no || ':' || revision, ',' ORDER BY row_no)
                   FILTER (WHERE status = 'ready'), ''), 'UTF8')) AS digest,
               COALESCE(array_agg(id) FILTER (WHERE status = 'ready'), '{}') AS ready
        FROM preview
    """, batch).mappings().one()  # nosec B608
    if found["open"]:
        raise Refused(409, "rows_open", "Correct or leave out every refused and conflicting line first.")
    # A receipt never changes, so its job comes first.
    batch = {**batch, **found, "receipt": uuid4(), "job": uuid4()}
    connection.exec_driver_sql("""
        INSERT INTO runtime.job (id, kind, occurrence_key, period_key, input_revision, input)
        VALUES (%(job)s, 'import_summary', %(receipt)s || '/1', 'once', 1,
                jsonb_build_object('receipt_id', %(receipt)s::uuid))
    """, batch)
    connection.exec_driver_sql("""
        INSERT INTO ingest.receipt
            (id, owner_id, workspace_id, batch_id, preview_revision, selection_hash, committed_count, job_id)
        SELECT %(receipt)s, owner_id, workspace_id, id, preview_revision, %(digest)s, %(amount)s, %(job)s
        FROM ingest.batch WHERE id = %(id)s
    """, batch)
    connection.exec_driver_sql("""
        UPDATE ingest.preview_row SET receipt_id = %(receipt)s WHERE batch_id = %(id)s AND id = ANY(%(ready)s::uuid[])
    """, batch)
    # A row older than the kept one is a conflict, so the newest kept revision is always the one before.
    connection.exec_driver_sql(LATEST + NEWEST + """
        , numbered AS (SELECT *, gen_random_uuid() AS new_id FROM latest WHERE receipt_id = %(receipt)s)
        INSERT INTO evidence.observation (id, owner_id, workspace_id, source_id, source_item, subject_kind,
            subject_key, effective_at, available_at, quality, rights_revision, payload, content_hash, prior_id, revision)
        SELECT n.new_id, b.owner_id, b.workspace_id, b.source_id, n.item, 'daily_price', n.subject, n.effective,
               (n.proposed->>'available_at')::timestamptz,
               CASE WHEN n.revision = 1 THEN 'unverified' ELSE 'unverified_corrected' END,
               b.rights_revision, n.proposed, sha256(convert_to(n.proposed::text, 'UTF8')),
               COALESCE(lag(n.new_id) OVER (PARTITION BY n.item ORDER BY n.item_revision), newest_id),
               n.item_revision
        FROM numbered AS n LEFT JOIN newest ON newest.source_item = n.item, ingest.batch AS b WHERE b.id = %(id)s
    """, batch)  # nosec B608
    connection.exec_driver_sql("UPDATE ingest.batch SET state = 'confirmed' WHERE id = %(id)s", batch)
    return batch["receipt"]
