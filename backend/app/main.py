import json
import logging
import time
from collections import defaultdict, deque
from datetime import UTC, datetime
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.router import router
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.errors import AppError

settings = get_settings()
logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger("forestry")
app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    docs_url="/api/docs" if settings.open_docs else None,
    openapi_url="/api/openapi.json" if settings.open_docs else None,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-Id"],
)

rate_windows: dict[str, deque[float]] = defaultdict(deque)
RATE_WINDOW_SECONDS = 60
RATE_WINDOW_MAX_KEYS = 10_000


def prune_rate_windows(now: float) -> None:
    stale = [key for key, window in rate_windows.items() if not window or window[-1] < now - RATE_WINDOW_SECONDS]
    for key in stale:
        rate_windows.pop(key, None)


@app.middleware("http")
async def request_context(request: Request, call_next):
    request_id = request.headers.get("X-Request-Id", str(uuid4()))
    request.state.request_id = request_id
    client = request.client.host if request.client else "unknown"
    key = f"{client}:{'login' if request.url.path.endswith('/auth/login') else 'general'}"
    limit = 20 if key.endswith("login") else 300
    now = time.monotonic()
    if len(rate_windows) > RATE_WINDOW_MAX_KEYS:
        prune_rate_windows(now)
    window = rate_windows[key]
    while window and window[0] < now - RATE_WINDOW_SECONDS:
        window.popleft()
    if len(window) >= limit:
        return JSONResponse(
            status_code=429,
            content={"type": "RATE_LIMITED", "title": "请求过于频繁", "status": 429, "detail": "请稍后再试", "request_id": request_id},
            headers={"Retry-After": "60", "X-Request-Id": request_id},
        )
    window.append(now)
    started = time.perf_counter()
    response = await call_next(request)
    duration_ms = round((time.perf_counter() - started) * 1000, 2)
    response.headers["X-Request-Id"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(self)"
    logger.info(
        json.dumps(
            {
                "level": "info",
                "event": "http_request",
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": duration_ms,
                "request_id": request_id,
            },
            ensure_ascii=False,
        )
    )
    return response


@app.exception_handler(AppError)
async def app_error_handler(request: Request, exc: AppError):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "type": exc.code,
            "title": exc.code,
            "status": exc.status_code,
            "detail": exc.detail,
            "errors": exc.errors,
            "request_id": request.state.request_id,
        },
    )


@app.exception_handler(RequestValidationError)
async def request_validation_handler(request: Request, exc: RequestValidationError):
    errors = [
        {"field": ".".join(str(item) for item in error["loc"][1:]), "message": error["msg"]}
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={
            "type": "REQUEST_VALIDATION_ERROR",
            "title": "请求参数校验失败",
            "status": 422,
            "detail": "请检查输入字段",
            "errors": errors,
            "request_id": request.state.request_id,
        },
    )


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception):
    logger.exception(
        json.dumps({"level": "error", "event": "unexpected_error", "request_id": request.state.request_id}, ensure_ascii=False)
    )
    return JSONResponse(
        status_code=500,
        content={
            "type": "INTERNAL_ERROR",
            "title": "服务器内部错误",
            "status": 500,
            "detail": "服务暂时不可用，请稍后重试",
            "request_id": request.state.request_id,
        },
    )


@app.get("/health")
def health():
    return {"status": "ok", "app": settings.app_name, "timestamp": datetime.now(UTC)}


@app.get("/ready")
def ready():
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        return {"status": "ok", "checks": {"database": "ok"}}
    except Exception:
        return JSONResponse(status_code=503, content={"status": "degraded", "checks": {"database": "failed"}})


app.include_router(router, prefix="/api")
