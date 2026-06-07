from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status

from src.agent.gemini_agent import run_agent
from src.api.auth import require_api_key
from src.api.models import ExecuteRequest, ExecuteResponse, SourceRef
from src.config import get_settings
from src.logging_config import get_logger

router = APIRouter(dependencies=[Depends(require_api_key)])
logger = get_logger(__name__)


@router.post("/execute", response_model=ExecuteResponse, tags=["Agent"])
async def execute(body: ExecuteRequest, request: Request) -> ExecuteResponse:
    """
    Execute a rare disease query using the Gemini agent and registered skills.

    The agent will autonomously decide which skills to call, synthesise their
    results, and return a structured answer with sources.
    """
    registry = request.app.state.registry
    settings = get_settings()

    if not len(registry):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No skills are registered. Service may still be starting.",
        )

    logger.info("execute.request", query_length=len(body.query), skill_hints=body.skill_hints)

    try:
        result = await run_agent(
            query=body.query,
            registry=registry,
            context=body.context,
            skill_hints=body.skill_hints,
        )
    except Exception as exc:
        logger.error("execute.agent_error", error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Agent execution failed: {exc}",
        )

    sources = [
        SourceRef(name=s.get("name", ""), url=s.get("url", ""))
        for s in result.get("sources", [])
        if s.get("url")
    ]

    return ExecuteResponse(
        answer=result["answer"],
        skills_used=result["skills_used"],
        sources=sources,
        model=settings.gemini_model,
    )
