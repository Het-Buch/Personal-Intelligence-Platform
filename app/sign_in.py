"""Sign a person in with a password and an authenticator code, and keep the session."""

from collections import Counter
from contextlib import contextmanager
from hashlib import sha256
import hmac
import logging
import re
import secrets
from threading import Lock
import time
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import DBAPIError, NoResultFound

from app import credentials, secret_store
from app.identity_store import call, call_row, clock_is_sound, reserve


log = logging.getLogger("uvicorn.error")
router = APIRouter(prefix="/v1")
SESSION, PRE_SESSION = "__Host-pip_session", "__Host-pip_pre_session"
TOKEN_HEADER = "X-CSRF-Token"  # nosec B105
REQUESTS_A_MINUTE = 60
# A restart makes a new key. The page then asks GET /v1/session for a new token.
_token_key = secrets.token_bytes(32)
_requests, _requests_lock = Counter(), Lock()


class Refused(Exception):
    """Stop the request with a reason that is safe to show."""

    def __init__(self, status: int, code: str, message: str, *, fields=(), headers=None, retryable=False):
        super().__init__(code)
        self.status, self.headers = status, headers
        self.error = {"code": code, "safe_message": message, "fields": list(fields), "retryable": retryable}

    def answer(self, request: Request) -> JSONResponse:
        body = {"request_id": str(request.state.request_id), "error": self.error}
        return JSONResponse(body, status_code=self.status, headers=self.headers)


def _sign_in_needed() -> Refused:
    return Refused(401, "sign_in_needed", "Sign in first.")


def _wrong_proof() -> Refused:
    """The same answer for an unknown, disabled or mistyped account, a wrong code and an old challenge."""
    return Refused(401, "sign_in_failed", "These sign-in details are not right.")


def _too_many(seconds: int) -> Refused:
    return Refused(429, "too_many_tries", "Too many tries. Wait, then try again.",
                   headers={"Retry-After": str(seconds)}, retryable=True)


def _refused_by_database(error: DBAPIError) -> bool:
    # 23514 is a proof that passed its limit while a table check waited.
    return getattr(error.orig, "sqlstate", None) in ("28000", "23514")


def _cookie(request: Request, name: str) -> str | None:
    value = request.cookies.get(name, "")
    return value if re.fullmatch("[A-Za-z0-9_-]{43}", value) else None


def _set_cookie(response: Response, name: str, value: str) -> None:
    response.set_cookie(name, value, path="/", secure=True, httponly=True, samesite="strict")


def _drop_cookie(response: Response, name: str) -> None:
    response.delete_cookie(name, path="/", secure=True, httponly=True, samesite="strict")


def _page_token(name: str, value: str) -> str:
    return hmac.digest(_token_key, f"{name}:{value}".encode(), "sha256").hex()


def with_page_token(name: str):
    """Make a dependency that returns the cookie only when the request also carries its page token."""
    def checked(request: Request) -> bytes:
        value = _cookie(request, name)
        sent = request.headers.get(TOKEN_HEADER, "")
        if value is None or not hmac.compare_digest(sent.encode(), _page_token(name, value).encode()):
            raise Refused(403, "page_expired", "This page is out of date. Load it again.", retryable=True)
        return value.encode()
    return checked


def count_use(who: bytes, limit: int) -> None:
    # ponytail: one process counts in memory and starts again each minute, so a restart forgets it and two
    # neighbouring minutes can hold 120. Move the count to a shared store when a second process serves requests.
    minute = int(time.monotonic() // 60)
    key = minute, sha256(who).digest()
    with _requests_lock:
        for old in [one for one in _requests if one[0] != minute]:
            del _requests[old]
        _requests[key] += 1
        if _requests[key] > limit:
            raise _too_many(60)


def _bind(connection, proof: bytes) -> None:
    try:
        connection.exec_driver_sql("SELECT identity.bind_session(%s)", (proof,))
    except DBAPIError as error:
        if not _refused_by_database(error):
            raise
        raise _sign_in_needed() from None


@contextmanager
def owner_scope(request: Request, counted: bool = True):
    """Open one transaction that can only reach the records of the signed-in person.

    A second scope of the same request is not counted again.
    """
    proof = (_cookie(request, SESSION) or "").encode()
    if not proof:
        raise _sign_in_needed()
    if counted:
        count_use(proof, REQUESTS_A_MINUTE)
    call(request.app.state.sign_in_engine, "touch_session", proof)
    engine = request.app.state.database_engine
    try:
        with engine.begin() as connection:
            _bind(connection, proof)
            yield connection
            # A read finds nothing once the scope has ended. If it is live now, it was live for every read before.
            if connection.exec_driver_sql("SELECT identity.scope_workspace()").scalar_one() is None:
                raise _sign_in_needed()
    except (DBAPIError, NoResultFound) as error:
        # Once the scope has ended, a write is refused or finds no row. Ask again whether the session is what ended.
        if isinstance(error, NoResultFound) or getattr(error.orig, "sqlstate", None) == "42501":
            with engine.begin() as connection:
                _bind(connection, proof)
        raise


def result_answer(request: Request, result: dict, **options) -> JSONResponse:
    return JSONResponse({"request_id": str(request.state.request_id), "result": result}, **options)


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Login(Body):
    email: str = Field(max_length=320)
    password: str = Field(max_length=4096)


class Automation(Body):
    stopped: bool


class Code(Body):
    challenge: str = Field(max_length=64)
    code: str = Field(max_length=16)


def _sign_in_engine(request: Request):
    engine = request.app.state.sign_in_engine
    if not clock_is_sound(engine):
        log.error("Sign-in is off because the clock looks wrong.")
        raise Refused(503, "clock_wrong", "The clock of this computer looks wrong. Set the right time first.")
    return engine


def _counted(engine, login: str, request: Request):
    attempt = reserve(engine, login, request.client.host)
    if attempt is None:
        raise _too_many(15 * 60)
    return attempt


def _offer_sign_in(request: Request, refusal: Refused) -> JSONResponse:
    """Refuse the request and give the page what it needs to sign in."""
    value = _cookie(request, PRE_SESSION) or secrets.token_urlsafe(32)
    response = refusal.answer(request)
    _set_cookie(response, PRE_SESSION, value)
    response.headers[TOKEN_HEADER] = _page_token(PRE_SESSION, value)
    return response


@router.get("/session")
def read_session(request: Request):
    """Return the open session. Without one, prepare the page to sign in."""
    try:
        with owner_scope(request) as connection:
            workspace = connection.exec_driver_sql("SELECT identity.scope_workspace()").scalar_one()
    except Refused as refusal:
        if refusal.status != 401:
            raise
        return _offer_sign_in(request, refusal)
    response = result_answer(request, {"workspace_id": str(workspace)})
    response.headers[TOKEN_HEADER] = _page_token(SESSION, _cookie(request, SESSION))
    return response


@router.post("/auth/login")
def login(body: Login, request: Request, pre_session: bytes = Depends(with_page_token(PRE_SESSION))):
    """Check the password. The answer opens the five-minute second step."""
    engine = _sign_in_engine(request)
    try:
        name = credentials.login_name(body.email)
    except ValueError:
        name = ""  # Counted and checked like any other unknown account.
    attempt = _counted(engine, name, request)
    account = call_row(engine, "sign_in_account", name)
    if not credentials.verify_password(account and account.password_hash, body.password):
        raise _wrong_proof()
    challenge = secrets.token_urlsafe(32)
    try:
        call(engine, "open_challenge", account.account_id, account.generation, attempt, challenge.encode(), pre_session)
    except DBAPIError as error:
        if not _refused_by_database(error):
            raise
        raise _wrong_proof() from None
    return result_answer(request, {"challenge": challenge, "seconds": 300})


@router.post("/auth/verify")
def verify(body: Code, request: Request, pre_session: bytes = Depends(with_page_token(PRE_SESSION))):
    """Check the authenticator code and open the session."""
    engine = _sign_in_engine(request)
    challenge = body.challenge.encode()
    known = call_row(engine, "count_code_try", challenge, pre_session)
    attempt = _counted(engine, known.login if known else "", request)
    step = None
    if known:
        secret = secret_store.load(f"authenticator/{known.secret_ref}")
        step = credentials.proved_step(secret, body.code, time.time())
    if step is None:
        raise _wrong_proof()
    session = secrets.token_urlsafe(32)
    earlier = _cookie(request, SESSION)
    try:
        call(engine, "finish_sign_in", challenge, pre_session, attempt, known.secret_ref, step, session.encode(),
             earlier and earlier.encode(), request.state.request_id)
    except DBAPIError as error:
        if not _refused_by_database(error):
            raise
        raise _wrong_proof() from None
    response = result_answer(request, {"signed_in": True})
    _set_cookie(response, SESSION, session)
    _drop_cookie(response, PRE_SESSION)
    response.headers[TOKEN_HEADER] = _page_token(SESSION, session)
    return response


@router.post("/auth/logout", status_code=204)
def logout(request: Request, session: bytes = Depends(with_page_token(SESSION))):
    """End this session and any session that replaced it."""
    call(request.app.state.sign_in_engine, "end_session", session, request.state.request_id)
    response = Response(status_code=204)
    _drop_cookie(response, SESSION)
    return response


def _automation(request: Request, stopped: bool, revision: int) -> JSONResponse:
    return result_answer(request, {"stopped": stopped, "revision": revision}, headers={"ETag": f'"{revision}"'})


@router.get("/controls/automation")
def read_automation(request: Request):
    with owner_scope(request) as connection:
        switch = connection.exec_driver_sql("SELECT stopped, revision FROM policy.control").one()
    return _automation(request, switch.stopped, switch.revision)


@router.patch("/controls/automation")
def set_automation(body: Automation, request: Request, session: bytes = Depends(with_page_token(SESSION)),
                   if_match: Annotated[str | None, Header()] = None):
    """Stop automation at once, or start it again with fresh proof. Work of before a stop never publishes."""
    # A stop has its own count, so that nothing else the page did can hold it up.
    count_use(b"stop:" + session if body.stopped else session, REQUESTS_A_MINUTE)
    engine, seen = request.app.state.sign_in_engine, None
    if not body.stopped:
        if if_match is None:
            raise Refused(428, "tag_needed", "Say which setting this change is for.")
        tag = re.fullmatch('"([0-9]{1,18})"', if_match)
        seen = tag and int(tag[1])
        engine = _sign_in_engine(request)
    call(engine, "touch_session", session)
    try:
        answer = call_row(engine, "set_automation", session, body.stopped, seen, request.state.request_id)
    except DBAPIError as error:
        if not _refused_by_database(error):
            raise
        raise _sign_in_needed() from None
    if answer.outcome == "old_proof":
        # Signing in again replaces this session with one that has fresh proof.
        return _offer_sign_in(request, Refused(403, "proof_needed", "Enter your password and a new code first."))
    if answer.outcome == "changed":
        raise Refused(412, "setting_changed", "This setting has changed. Load it again.", retryable=True)
    return _automation(request, body.stopped, answer.current_revision)
