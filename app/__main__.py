from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
import uvicorn

from app.database import DatabasePolicyError, LOCAL_HOST, create_database_engine, driver_summary


API_PORT = 8000
log = logging.getLogger("uvicorn.error")


def probe_database(engine):
    with engine.connect() as connection:
        connection.exec_driver_sql("SET LOCAL statement_timeout = '2s'")
        connection.exec_driver_sql("SELECT 1")


@asynccontextmanager
async def lifespan(application: FastAPI):
    engine = create_database_engine()
    try:
        probe_database(engine)
        log.info("Synthetic database checked. %s.", driver_summary())
        application.state.database_engine = engine
        yield
    finally:
        application.state.database_engine = None
        engine.dispose()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.state.database_engine = None


@app.middleware("http")
async def require_local_authority(request: Request, call_next):
    if request.headers.getlist("host") != [f"{LOCAL_HOST}:{API_PORT}"]:
        return JSONResponse({"detail": "Invalid Host"}, status_code=400)
    return await call_next(request)


@app.get("/v1/health")
def health(request: Request):
    engine = request.app.state.database_engine
    headers = {"Cache-Control": "no-store"}
    if engine is not None:
        try:
            probe_database(engine)
        except (DatabasePolicyError, SQLAlchemyError):
            pass
        else:
            return JSONResponse({"status": "ok"}, headers=headers)
    return JSONResponse({"status": "unavailable"}, status_code=503, headers=headers)


if __name__ == "__main__":
    uvicorn.run(app, host=LOCAL_HOST, port=API_PORT, proxy_headers=False, access_log=False)
