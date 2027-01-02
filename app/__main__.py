from contextlib import asynccontextmanager
import logging
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DBAPIError, SQLAlchemyError, TimeoutError as PoolTimeout
from starlette.exceptions import HTTPException
import uvicorn

from app import file_import, privacy, sign_in
from app.database import DatabasePolicyError, LOCAL_HOST, SIGN_IN_ROLE, create_database_engine, driver_summary
from app.error_log import keep, show, trace
from app.price_file import MAX_BYTES
from app.sign_in import Refused


API_PORT = 8000
BODY_LIMIT = 64 * 1024
SAFE_HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}
log = logging.getLogger("uvicorn.error")


def probe_database(engine):
    with engine.connect() as connection:
        connection.exec_driver_sql("SET LOCAL statement_timeout = '2s'")
        connection.exec_driver_sql("SELECT 1")


@asynccontextmanager
async def lifespan(application: FastAPI):
    try:
        engine, sign_in_engine = create_database_engine(keep=4), create_database_engine(SIGN_IN_ROLE, keep=4)
        for one in (engine, sign_in_engine):
            probe_database(one)
        log.info("Synthetic database checked. %s.", driver_summary())
    except Exception as error:
        # Only the text of our own policy holds no private value. The server prints whatever is raised here.
        policy = f" {error}" if isinstance(error, DatabasePolicyError) else ""
        log.error("The app cannot start: %s.%s", trace(error), policy)
        raise RuntimeError("See the line above.") from None
    application.state.database_engine = engine
    application.state.sign_in_engine = sign_in_engine
    try:
        yield
    finally:
        application.state.database_engine = application.state.sign_in_engine = None
        for one in (engine, sign_in_engine):
            one.dispose()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.state.database_engine = app.state.sign_in_engine = None
app.include_router(sign_in.router)
app.include_router(file_import.router)
app.include_router(privacy.router)


def _refusal(request: Request) -> Refused | None:
    """Check what every request needs before anything reads its body."""
    address, headers = f"{LOCAL_HOST}:{API_PORT}", request.headers
    if headers.getlist("host") != [address]:
        return Refused(400, "wrong_host", "Open the app at its own address.")
    changes = request.method not in ("GET", "HEAD")
    # A browser names where a request comes from. "none" is the person's own address bar.
    if headers.get("sec-fetch-site", "none") not in ("same-origin", "none") or (
            changes and headers.getlist("origin") != [f"http://{address}"]):
        return Refused(403, "wrong_origin", "This request did not come from the app.")
    # Logout is the one change without a body. Every other one must say how long its body is.
    unsized = changes and "content-length" not in headers and request.url.path != "/v1/auth/logout"
    if unsized or "transfer-encoding" in headers:
        return Refused(411, "length_needed", "Send the length of the request.")
    limit = MAX_BYTES if (request.method, request.url.path) == ("POST", "/v1/imports") else BODY_LIMIT
    if int(headers.get("content-length", 0)) > limit:
        return Refused(413, "too_large", "This request is too large.")
    return None


def _failure(request: Request, error: Exception) -> Refused:
    log.error("Request %s failed: %s.", request.state.request_id, trace(error))
    if isinstance(error, (DBAPIError, DatabasePolicyError, PoolTimeout)):
        return Refused(503, "unavailable", "The app cannot reach its records now.", retryable=True)
    return Refused(500, "failed", "Something went wrong.")


@app.middleware("http")
async def guard(request: Request, call_next):
    request.state.request_id = uuid4()
    refusal = _refusal(request)
    try:
        response = refusal.answer(request) if refusal else await call_next(request)
    except Exception as error:
        response = _failure(request, error).answer(request)
    response.headers.update(SAFE_HEADERS)
    return response


@app.exception_handler(Refused)
async def show_refusal(request: Request, refusal: Refused):
    return refusal.answer(request)


@app.exception_handler(RequestValidationError)
async def show_invalid(request: Request, error: RequestValidationError):
    # The default answer repeats what was sent, which can be a password. Name only our own fields.
    fields = {str(one["loc"][-1]) for one in error.errors() if one["type"] not in ("extra_forbidden", "json_invalid")}
    return Refused(422, "invalid", "Some details are missing or not valid.", fields=sorted(fields)).answer(request)


@app.exception_handler(HTTPException)
async def show_http_error(request: Request, error: HTTPException):
    return Refused(error.status_code, "not_available", "This is not available.", headers=error.headers).answer(request)


@app.get("/v1/health")
def health(request: Request):
    engines = request.app.state.database_engine, request.app.state.sign_in_engine
    if None not in engines:
        try:
            for engine in engines:
                probe_database(engine)
        except (DatabasePolicyError, SQLAlchemyError):
            pass
        else:
            return {"status": "ok"}
    return JSONResponse({"status": "unavailable"}, status_code=503)


if __name__ == "__main__":
    show()
    keep(log, "app")
    # Without a setup of its own, uvicorn leaves the two lines above as they are.
    try:
        uvicorn.run(app, host=LOCAL_HOST, port=API_PORT, proxy_headers=False, access_log=False, log_config=None)
    except SystemExit as error:
        log.error("The app did not start: code %s. Another program may be using port %s.", error.code, API_PORT)
        raise
