from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class Skill(ABC):
    """
    Base class for all ardent-bioclaw skills.

    Subclass this, set `name`, `description`, and `input_schema`, then implement
    `execute`. The registry auto-discovers all concrete subclasses in the
    `skills/medical/` package at startup.

    `input_schema` must be a JSON Schema object dict compatible with Gemini's
    FunctionDeclaration parameters field, e.g.:

        input_schema = {
            "type": "object",
            "properties": {
                "disease_name": {"type": "string", "description": "..."},
            },
            "required": ["disease_name"],
        }
    """

    name: str
    description: str
    input_schema: dict[str, Any]

    @abstractmethod
    async def execute(self, **kwargs: Any) -> dict[str, Any]:
        """
        Run the skill. Return a dict with at minimum a "data" key.
        Optionally include a "sources" list of {name, url} dicts so the
        agent can surface them to the caller.
        """

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        for attr in ("name", "description", "input_schema"):
            if not hasattr(cls, attr):
                raise TypeError(f"Skill subclass {cls.__name__!r} must define '{attr}'")
