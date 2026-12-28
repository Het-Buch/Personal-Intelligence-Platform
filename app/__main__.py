from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
import uvicorn

from app.database import LOCAL_HOST, create_database_engine, driver_summary


API_PORT = 8000
log = logging.getLogger("uvicorn.error")


@asynccontextmanager
async def lifespan(application: FastAPI):
    engine = create_database_engine()
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("SELECT 1")
        log.info("Synthetic database checked. %s.", driver_summary())
        application.state.database_checked = True
        yield
    finally:
        application.state.database_checked = False
        engine.dispose()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.state.database_checked = False


@app.middleware("http")
async def require_local_authority(request: Request, call_next):
    if request.headers.getlist("host") != [f"{LOCAL_HOST}:{API_PORT}"]:
        return JSONResponse({"detail": "Invalid Host"}, status_code=400)
    return await call_next(request)


@app.get("/v1/health")
async def health():
    if not app.state.database_checked:
        return JSONResponse({"status": "unavailable"}, status_code=503)
    return {"status": "ok"}


if __name__ == "__main__":
    uvicorn.run(app, host=LOCAL_HOST, port=API_PORT, proxy_headers=False, access_log=False)
