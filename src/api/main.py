from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse

from src.api.models import ErrorResponse
from src.api.routes import execute, health, skills
from src.config import get_settings
from src.logging_config import configure_logging, get_logger
from src.skills.registry import SkillRegistry

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_format)

    logger.info(
        "startup",
        model=settings.gemini_model,
        port=settings.service_port,
    )

    registry = SkillRegistry(disabled=settings.disabled_skill_set)
    count = registry.discover_package("src.skills.medical")
    logger.info("startup.skills_loaded", count=count)

    app.state.registry = registry
    yield

    logger.info("shutdown")


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="Ardent BioClaw",
        description=(
            "Rare disease intelligence service. Gemini-powered, skill-based medical AI. "
            "All endpoints except /health require Bearer token authentication."
        ),
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    # Reject requests with unexpected Host headers (defense against host header injection)
    app.add_middleware(
        TrustedHostMiddleware,
        allowed_hosts=["*"],  # nginx handles host validation; keep permissive here
    )

    # ── Security headers on every response ──────────────────────────────────
    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    # ── Global exception handler ─────────────────────────────────────────────
    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        logger.error("unhandled_exception", error=str(exc), path=request.url.path)
        return JSONResponse(
            status_code=500,
            content=ErrorResponse(error="Internal server error", detail=None).model_dump(),
        )

    # ── Routes ───────────────────────────────────────────────────────────────
    app.include_router(health.router)
    app.include_router(execute.router)
    app.include_router(skills.router)

    return app


app = create_app()
