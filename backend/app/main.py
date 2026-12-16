"""FastAPI application factory for FixMemory AI."""

from __future__ import annotations

import logging
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .config import Settings, get_settings
from .errors import AppError
from .routers.api import router as api_router
from .services.analysis import AnalysisService
from .services.benchmark import BenchmarkService
from .services.datasets import DatasetService
from .services.hindsight import HindsightClient
from .services.llm import GroqClient
from .services.memory import MemoryService
from .services.patterns import PatternService
from .storage import make_storage

logger = logging.getLogger("fixmemory")
MAX_BODY_BYTES = 1_000_000


def _error(status_code: int, code: str, message: str, details: list | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message, "details": details or []}},
    )


def create_app(
    settings: Settings | None = None,
    *,
    hindsight_transport: httpx.AsyncBaseTransport | None = None,
    groq_transport: httpx.AsyncBaseTransport | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    rate_buckets: dict[str, deque[float]] = defaultdict(deque)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        storage = make_storage(settings)
        await storage.init()
        hindsight = HindsightClient(settings, transport=hindsight_transport)
        groq = GroqClient(settings, transport=groq_transport)
        datasets = DatasetService(settings)
        memory = MemoryService(settings, hindsight, storage)
        analysis = AnalysisService(settings, hindsight, groq, storage)
        app.state.settings = settings
        app.state.storage = storage
        app.state.hindsight = hindsight
        app.state.groq = groq
        app.state.datasets = datasets
        app.state.memory = memory
        app.state.analysis = analysis
        app.state.patterns = PatternService(settings, hindsight, storage)
        app.state.benchmark = BenchmarkService(settings, analysis, memory, hindsight, storage, datasets)
        try:
            yield
        finally:
            await hindsight.aclose()
            await groq.aclose()
            await storage.close()

    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "FixMemory AI backend. It analyzes incidents with Groq, uses Hindsight Cloud for "
            "historical incident memory (Retain, Recall, Reflect, failed-fix guardrail) and stores "
            "incident, analysis, feedback and benchmark records in Supabase (SQLite locally).\n\n"
            "All responses are JSON. Errors always use the shape "
            "`{\"error\": {\"code\", \"message\", \"details\"}}` with safe messages: no stack traces, "
            "no upstream bodies and no API keys.\n\n"
            "Validation limits: analysis body <= 1 MB, error_logs <= 20000 chars, description <= 4000 chars, "
            "API requests are rate limited per client IP. Interactive reference: /docs (OpenAPI JSON: /openapi.json)."
        ),
        openapi_tags=[
            {"name": "System", "description": "Health check and public configuration."},
            {"name": "Incidents", "description": "Incident submission, analysis and history."},
            {"name": "Feedback", "description": "Human-verified developer feedback and memory sync retry."},
            {"name": "Memory", "description": "Hindsight memory stats, audit events, historical retrieval and seeding."},
            {"name": "Patterns", "description": "Recurring incident patterns from Hindsight Reflect."},
            {"name": "Benchmark", "description": "Memory comparison: with Hindsight vs without Hindsight."},
            {"name": "Demo", "description": "Sample incidents for the dashboard."},
        ],
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url=None,
        openapi_url="/openapi.json",
    )

    @app.middleware("http")
    async def guard(request: Request, call_next):
        started = time.perf_counter()
        path = request.url.path
        headers = {
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
        }
        if request.method == "OPTIONS" or not path.startswith("/api/"):
            response = await call_next(request)
            response.headers.update(headers)
            return response

        content_length = request.headers.get("content-length")
        if content_length and content_length.isdigit() and int(content_length) > MAX_BODY_BYTES:
            return _error(413, "payload_too_large", "The request body is too large (limit 1 MB).")

        limit = settings.rate_limit_per_minute
        if limit > 0 and path != "/api/health":
            now = time.monotonic()
            key = request.client.host if request.client else "unknown"
            if len(rate_buckets) > 5000:
                for old_key in [k for k, bucket in rate_buckets.items() if not bucket or bucket[-1] < now - 60.0]:
                    rate_buckets.pop(old_key, None)
            bucket = rate_buckets[key]
            cutoff = now - 60.0
            while bucket and bucket[0] < cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                response = _error(429, "rate_limited", "Too many requests. Try again shortly.")
                response.headers.update(headers)
                response.headers["Retry-After"] = "30"
                return response
            bucket.append(now)

        response = await call_next(request)
        response.headers.update(headers)
        response.headers["X-Response-Time-Ms"] = str(int((time.perf_counter() - started) * 1000))
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_origin_regex=r"https://[a-z0-9-]+\.vercel\.app" if settings.allow_vercel_previews else None,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
        expose_headers=["X-Response-Time-Ms"],
        max_age=600,
    )

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        return _error(exc.status_code, exc.code, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        details: list[dict[str, str]] = []
        for error in exc.errors()[:10]:
            location = [str(part) for part in error.get("loc", []) if part not in ("body", "query", "path")]
            message = str(error.get("msg") or "Invalid value")
            if message.startswith("Value error, "):
                message = message[len("Value error, ") :]
            details.append({"field": ".".join(location), "message": message[:300]})
        first = details[0]["message"] if details else "Request validation failed."
        return _error(422, "validation_error", first, details)

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        codes = {
            400: "bad_request",
            404: "not_found",
            405: "method_not_allowed",
            413: "payload_too_large",
            429: "rate_limited",
        }
        code = codes.get(exc.status_code, "http_error")
        if exc.status_code == 404:
            message = "Resource not found."
        elif isinstance(exc.detail, str):
            message = exc.detail
        else:
            message = "Request failed."
        return _error(exc.status_code, code, message)

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return _error(500, "internal_error", "An unexpected server error occurred.")

    @app.get("/")
    async def root() -> dict[str, str]:
        return {
            "service": settings.app_name,
            "version": settings.app_version,
            "docs": "/docs",
            "health": "/api/health",
        }

    app.include_router(api_router)
    return app


app = create_app()
