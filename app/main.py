import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.v1.transcripts import router as transcripts_router
from app.config import get_settings
from app.core.exceptions import TranscriptAPIError
from app.core.logging import configure_logging, get_logger, new_request_id, request_id_ctx
from app.db.session import init_db

settings = get_settings()
configure_logging(settings.log_level)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    logger.info("Startup complete (environment=%s)", settings.environment)
    yield


app = FastAPI(
    title="Transcript Processing API",
    description=(
        "Extracts structured academic data (student info, GPA, subjects, "
        "grades, credits) from university transcript PDFs."
    ),
    version="1.0.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def add_request_context(request: Request, call_next):
    # tags every log line for this request with an id, and logs how long
    # it took -- useful since OCR requests can be slow and we want to be
    # able to trace one specific request through the logs
    token = request_id_ctx.set(new_request_id())
    start = time.perf_counter()
    try:
        response = await call_next(request)
    finally:
        request_id_ctx.reset(token)
    duration_ms = (time.perf_counter() - start) * 1000
    logger.info(
        "%s %s -> %s (%.1fms)",
        request.method,
        request.url.path,
        getattr(response, "status_code", "?"),
        duration_ms,
    )
    return response


@app.exception_handler(TranscriptAPIError)
async def handle_api_error(request: Request, exc: TranscriptAPIError):
    # every known error type gets turned into the same {"error": {...}} shape
    logger.warning("%s: %s", exc.code, exc.message)
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.code, "message": exc.message}},
    )


@app.exception_handler(Exception)
async def handle_unexpected_error(request: Request, exc: Exception):
    # catch-all so a stack trace never leaks to the client; still logged in full
    logger.exception("Unhandled exception")
    return JSONResponse(
        status_code=500,
        content={
            "error": {
                "code": "INTERNAL_ERROR",
                "message": "An unexpected error occurred while processing "
                "your request.",
            }
        },
    )


@app.get("/health", tags=["meta"])
def health() -> dict:
    return {"status": "ok"}


app.include_router(transcripts_router)
