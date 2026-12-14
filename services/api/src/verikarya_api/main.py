"""VeriKarya FastAPI Application Factory with Defense-in-Depth Security."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import (
    BaseHTTPMiddleware,
    RequestResponseEndpoint,
)
from starlette.responses import Response

from .core.config import settings
from .core.rate_limit import RateLimitMiddleware, build_rate_limiter
from .core.security import init_jwt_revocation_from_url
from .infrastructure.database import (
    AsyncSessionLocal,
    create_engine_for_url,
    init_db_schema,
)
from .infrastructure.storage import SubmissionFileStore
from .routers import (
    admin_oai,
    auth,
    corpus,
    exports,
    health,
    reports,
    submissions,
    verify,
    webhooks,
)
from .services.job_queue import ScanJobRegistry
from .services.seed_service import seed_initial_workspace

logger = logging.getLogger(__name__)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach hardened OWASP HTTP security headers on every response."""

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault(
            "Referrer-Policy", "strict-origin-when-cross-origin"
        )
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
        )
        response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        if settings.is_production:
            response.headers.setdefault(
                "Strict-Transport-Security",
                "max-age=63072000; includeSubDomains",
            )
        return response


def create_app(
    *,
    database_url: str | None = None,
    storage_dir: Path | None = None,
    rate_limit_requests: int | None = None,
    auth_rate_limit_requests: int = 20,
    seed_demo: bool | None = None,
) -> FastAPI:
    """Build a clean, testable FastAPI application instance."""
    should_seed_demo = (
        (not settings.is_production) if seed_demo is None else seed_demo
    )
    target_storage = storage_dir or settings.storage_dir
    file_store = SubmissionFileStore(target_storage)
    limiter = build_rate_limiter(
        max_requests=rate_limit_requests or settings.rate_limit_requests,
        window_seconds=settings.rate_limit_window_seconds,
        redis_url=settings.redis_url,
        prefix="vk:rl:api",
    )
    auth_limiter = build_rate_limiter(
        max_requests=max(1, auth_rate_limit_requests),
        window_seconds=settings.rate_limit_window_seconds,
        redis_url=settings.redis_url,
        prefix="vk:rl:auth",
    )
    init_jwt_revocation_from_url(settings.redis_queue_url or settings.redis_url)
    # Never log full outbound URLs with query-string API keys at INFO level
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    scan_jobs = ScanJobRegistry()

    custom_engine = create_engine_for_url(database_url) if database_url else None
    custom_session_maker = None
    if custom_engine is not None:
        from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

        custom_session_maker = async_sessionmaker(
            bind=custom_engine,
            expire_on_commit=False,
            class_=AsyncSession,
        )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        await init_db_schema(custom_engine)
        if should_seed_demo:
            maker = custom_session_maker or AsyncSessionLocal
            async with maker() as sess:
                await seed_initial_workspace(sess, file_store)
        yield
        await scan_jobs.shutdown()
        if custom_engine is not None:
            await custom_engine.dispose()

    app = FastAPI(
        title="VeriKarya Academic Integrity API",
        version="2.0.0",
        docs_url=None if settings.is_production else "/v1/docs",
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.file_store = file_store
    app.state.rate_limiter = limiter
    app.state.auth_rate_limiter = auth_limiter
    app.state.scan_jobs = scan_jobs
    app.state.session_maker = custom_session_maker or AsyncSessionLocal
    app.state.last_ready_ok_monotonic = 0.0

    if custom_session_maker is not None:
        from collections.abc import AsyncGenerator

        from sqlalchemy.ext.asyncio import AsyncSession

        from .infrastructure.database import get_db

        async def _override_db() -> AsyncGenerator[AsyncSession, None]:
            async with custom_session_maker() as sess:
                try:
                    yield sess
                finally:
                    await sess.close()

        app.dependency_overrides[get_db] = _override_db

    # Starlette applies middleware LIFO: RateLimit -> SecurityHeaders -> CORS
    app.add_middleware(
        RateLimitMiddleware, limiter=limiter, auth_limiter=auth_limiter
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Idempotency-Key",
            "X-Turnitin-Signature",
        ],
        expose_headers=["Content-Disposition"],
    )

    @app.exception_handler(Exception)
    async def _unhandled_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.exception(
            "Unhandled API exception on %s %s",
            request.method,
            request.url.path,
            exc_info=exc,
        )
        return JSONResponse(
            status_code=500,
            content={
                "detail": (
                    "Terjadi kesalahan internal server. Silakan coba lagi."
                )
            },
        )

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(submissions.router)
    app.include_router(reports.router)
    app.include_router(corpus.router)
    app.include_router(exports.router)
    app.include_router(verify.router)
    app.include_router(webhooks.router)
    app.include_router(admin_oai.router)
    return app


app = create_app()
