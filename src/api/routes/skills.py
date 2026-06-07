from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status

from src.api.auth import require_api_key
from src.api.models import (
    RegisterSkillRequest,
    RegisterSkillResponse,
    SkillInfo,
    SkillsResponse,
)

router = APIRouter(dependencies=[Depends(require_api_key)])


@router.get("/skills", response_model=SkillsResponse, tags=["Skills"])
async def list_skills(request: Request) -> SkillsResponse:
    """Return all registered skills with their names, descriptions, and input schemas."""
    registry = request.app.state.registry
    skills = [
        SkillInfo(
            name=s.name,
            description=s.description,
            input_schema=s.input_schema,
        )
        for s in registry.all()
    ]
    return SkillsResponse(count=len(skills), skills=skills)


@router.post(
    "/skills/register",
    response_model=RegisterSkillResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Skills"],
)
async def register_skill(
    body: RegisterSkillRequest,
    request: Request,
) -> RegisterSkillResponse:
    """
    Dynamically load and register a Skill subclass from a Python file.

    The file must contain at least one concrete subclass of `src.skills.base.Skill`.
    The file must be accessible on the container filesystem (mount it as a volume).
    """
    registry = request.app.state.registry
    try:
        registered = registry.load_from_file(body.file_path, body.class_name)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Failed to load skill: {exc}",
        )

    if not registered:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No valid Skill subclasses found in the provided file.",
        )

    return RegisterSkillResponse(
        registered=registered,
        message=f"Successfully registered {len(registered)} skill(s): {', '.join(registered)}",
    )
