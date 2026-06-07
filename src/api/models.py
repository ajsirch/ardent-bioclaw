from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ExecuteRequest(BaseModel):
    query: str = Field(..., min_length=3, max_length=2000, description="The question or task to execute")
    context: dict[str, Any] | None = Field(
        None,
        description="Optional patient/case context (e.g. age, diagnosis, gene variant)",
    )
    skill_hints: list[str] | None = Field(
        None,
        description="Optional list of skill slugs to prefer (agent may use others too)",
    )


class SourceRef(BaseModel):
    name: str
    url: str


class ExecuteResponse(BaseModel):
    answer: str
    skills_used: list[str]
    sources: list[SourceRef]
    model: str


class SkillInfo(BaseModel):
    name: str
    description: str
    input_schema: dict[str, Any]


class SkillsResponse(BaseModel):
    count: int
    skills: list[SkillInfo]


class RegisterSkillRequest(BaseModel):
    file_path: str = Field(
        ...,
        description="Absolute path to a Python file containing a Skill subclass",
    )
    class_name: str | None = Field(
        None,
        description="Specific class name to load (loads all Skill subclasses if omitted)",
    )


class RegisterSkillResponse(BaseModel):
    registered: list[str]
    message: str


class HealthResponse(BaseModel):
    status: str
    model: str
    skills_loaded: int
    version: str = "0.1.0"


class ErrorResponse(BaseModel):
    error: str
    detail: str | None = None
