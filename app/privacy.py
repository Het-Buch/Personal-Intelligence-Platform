"""Give the owner their own records of one source. A request with fresh proof opens the export for a day."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import Field

from app.file_import import _audit, _row
from app.sign_in import SESSION, Body, Refused, _offer_sign_in, owner_scope, result_answer, with_page_token


router = APIRouter(prefix="/v1/privacy")
PART_ROWS = 10_000


class Export(Body):
    source: Annotated[UUID, Field(strict=False)]


@router.post("/exports", dependencies=[Depends(with_page_token(SESSION))])
def create_export(body: Export, request: Request):
    """Open an export of one source for 24 hours. The database asks for the fresh proof again when it is stored."""
    with owner_scope(request) as connection:
        # Wait for an import that is being kept now. Otherwise its rows could appear between two parts of the export.
        _row(connection, "SELECT id FROM ingest.source WHERE id = %(id)s FOR SHARE", {"id": body.source})
        fresh = connection.exec_driver_sql("SELECT identity.scope_has_fresh_proof()").scalar_one()
        if fresh:
            made = _row(connection, """
                INSERT INTO privacy.request (kind, scope_token) VALUES ('export', %(source)s)
                RETURNING id, kind, scope_token AS source, expires_at
            """, {"source": body.source})
            _audit(connection, request, "privacy.export", body.source)
    if not fresh:
        return _offer_sign_in(request, Refused(403, "proof_needed", "Enter your password and a new code first."))
    return result_answer(request, _shown(made), status_code=201)


def _shown(found: dict) -> dict:
    return {"request_id": str(found["id"]), "kind": found["kind"], "source": str(found["source"]),
            "expires_at": found["expires_at"].isoformat()}


def _open(connection, request_id: UUID) -> dict:
    """Return a request of this person that has not ended."""
    return _row(connection, """
        SELECT id, kind, scope_token AS source, confirmed_at, expires_at FROM privacy.request
        WHERE id = %(id)s AND expires_at > clock_timestamp()
    """, {"id": request_id})


@router.get("/requests/{request_id}")
def read_request(request: Request, request_id: UUID):
    with owner_scope(request) as connection:
        found = _open(connection, request_id)
    return result_answer(request, _shown(found))


@router.get("/exports/{request_id}")
def read_export(request: Request, request_id: UUID, after: UUID | None = None):
    """Return one part of the kept prices. What was kept before the request never changes, so the parts fit together."""
    with owner_scope(request) as connection:
        found = _open(connection, request_id)
        result = _row(connection, """
            SELECT (SELECT jsonb_build_object('provider', provider, 'purpose', purpose, 'rights_state', rights_state)
                    FROM ingest.source WHERE id = %(source)s) AS source,
                (SELECT COALESCE(jsonb_agg(one ORDER BY confirmed_at, import_id), '[]') FROM (
                    SELECT b.id AS import_id, b.created_at, r.confirmed_at, r.committed_count
                    FROM ingest.batch AS b JOIN ingest.receipt AS r ON r.batch_id = b.id
                    WHERE b.source_id = %(source)s AND r.confirmed_at <= %(confirmed_at)s) AS one) AS imports,
                (SELECT COALESCE(jsonb_agg(one ORDER BY id), '[]') FROM (
                    SELECT id, prior_id, revision, quality, ingested_at, payload FROM evidence.observation
                    WHERE source_id = %(source)s AND ingested_at <= %(confirmed_at)s
                      AND (%(after)s::uuid IS NULL OR id > %(after)s)
                    ORDER BY id LIMIT %(limit)s) AS one) AS prices
        """, {**found, "after": after, "limit": PART_ROWS + 1})
    more = len(result["prices"]) > PART_ROWS
    result["prices"] = result["prices"][:PART_ROWS]
    return result_answer(request, {**result, "next": result["prices"][-1]["id"] if more else None},
                         headers={"Content-Disposition": 'attachment; filename="export.json"'})
