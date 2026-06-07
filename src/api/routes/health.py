from __future__ import annotations

from fastapi import APIRouter, Request

from src.api.models import HealthResponse
from src.config import get_settings

router = APIRouter()


@router.get("/health", response_model=HealthResponse, tags=["System"])
async def health(request: Request) -> HealthResponse:
    """Liveness check — no authentication required."""
    registry = request.app.state.registry
    settings = get_settings()
    return HealthResponse(
        status="ok",
        model=settings.gemini_model,
        skills_loaded=len(registry),
    )
