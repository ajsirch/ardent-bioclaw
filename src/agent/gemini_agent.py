from __future__ import annotations

import asyncio
import json
from typing import Any

import google.generativeai as genai
from google.generativeai.types import FunctionDeclaration, Tool

from src.agent.prompt import SYSTEM_PROMPT
from src.config import get_settings
from src.logging_config import get_logger
from src.skills.registry import SkillRegistry

logger = get_logger(__name__)

# Maximum agentic turns before we force a final answer to avoid infinite loops
MAX_TURNS = 8


def _build_gemini_tools(registry: SkillRegistry) -> list[Tool]:
    """Convert every registered skill into a Gemini FunctionDeclaration."""
    declarations = []
    for skill in registry.all():
        declarations.append(
            FunctionDeclaration(
                name=skill.name,
                description=skill.description,
                parameters=skill.input_schema,
            )
        )
    if not declarations:
        return []
    return [Tool(function_declarations=declarations)]


async def run_agent(
    query: str,
    registry: SkillRegistry,
    context: dict[str, Any] | None = None,
    skill_hints: list[str] | None = None,
) -> dict[str, Any]:
    """
    Run one full agentic turn: Gemini reasons → calls skills → synthesises answer.
    Returns a dict with keys: answer, skills_used, sources.
    """
    settings = get_settings()

    genai.configure(api_key=settings.gemini_api_key)
    model = genai.GenerativeModel(
        model_name=settings.gemini_model,
        system_instruction=SYSTEM_PROMPT,
        generation_config=genai.types.GenerationConfig(
            temperature=settings.gemini_temperature,
            max_output_tokens=settings.gemini_max_output_tokens,
        ),
    )

    tools = _build_gemini_tools(registry)

    # Build the initial user message, injecting any provided context
    user_message = query
    if context:
        ctx_lines = "\n".join(f"- {k}: {v}" for k, v in context.items())
        user_message = f"{query}\n\n[Patient/Case Context]\n{ctx_lines}"
    if skill_hints:
        enabled = ", ".join(skill_hints)
        user_message += f"\n\n[Preferred skills to use: {enabled}]"

    chat = model.start_chat(history=[])

    skills_used: list[str] = []
    sources: list[dict] = []
    turns = 0

    response = await asyncio.to_thread(
        chat.send_message,
        user_message,
        tools=tools or None,
    )

    while turns < MAX_TURNS:
        turns += 1
        candidate = response.candidates[0]

        # Collect any function calls in this response
        function_calls = [
            part.function_call
            for part in candidate.content.parts
            if hasattr(part, "function_call") and part.function_call.name
        ]

        if not function_calls:
            # No more tool calls — extract final text and return
            text_parts = [
                part.text
                for part in candidate.content.parts
                if hasattr(part, "text") and part.text
            ]
            answer = "\n".join(text_parts).strip()
            return {
                "answer": answer,
                "skills_used": list(dict.fromkeys(skills_used)),  # deduplicated, ordered
                "sources": sources,
            }

        # Execute all skill calls (up to MAX_CONCURRENT_SKILLS concurrently)
        tool_results = await _execute_skills(
            function_calls, registry, skills_used, sources, settings.max_concurrent_skills
        )

        # Feed results back to Gemini
        response = await asyncio.to_thread(
            chat.send_message,
            tool_results,
        )

    # Fallback: force a text answer after hitting turn limit
    logger.warning("agent.max_turns_reached", turns=turns, query=query[:120])
    text_parts = [
        part.text
        for part in response.candidates[0].content.parts
        if hasattr(part, "text") and part.text
    ]
    return {
        "answer": "\n".join(text_parts).strip() or "I was unable to produce a complete answer within the allowed reasoning steps. Please try a more specific query.",
        "skills_used": list(dict.fromkeys(skills_used)),
        "sources": sources,
    }


async def _execute_skills(
    function_calls: list,
    registry: SkillRegistry,
    skills_used: list[str],
    sources: list[dict],
    max_concurrent: int,
) -> list:
    """Run skill calls concurrently and return Gemini-formatted tool response parts."""
    sem = asyncio.Semaphore(max_concurrent)

    async def _call_one(fc) -> dict:
        async with sem:
            name = fc.name
            args = dict(fc.args) if fc.args else {}
            logger.info("skill.invoke", skill=name, args=args)
            try:
                result = await registry.invoke(name, **args)
                skills_used.append(name)
                if isinstance(result, dict) and "sources" in result:
                    sources.extend(result.pop("sources", []))
                return {"function_response": {"name": name, "response": result}}
            except Exception as exc:
                logger.error("skill.error", skill=name, error=str(exc))
                return {
                    "function_response": {
                        "name": name,
                        "response": {"error": str(exc), "data": None},
                    }
                }

    results = await asyncio.gather(*[_call_one(fc) for fc in function_calls])
    # Gemini expects a list of Parts; wrap each as a genai.protos.Part
    return [genai.protos.Part(**r) for r in results]
