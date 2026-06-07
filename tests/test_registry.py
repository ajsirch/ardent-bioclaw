"""Unit tests for the skill registry — no live API calls."""
from __future__ import annotations

import pytest

from src.skills.base import Skill
from src.skills.registry import SkillRegistry


class _DummySkill(Skill):
    name = "dummy_skill"
    description = "A test skill"
    input_schema = {
        "type": "object",
        "properties": {"msg": {"type": "string"}},
        "required": ["msg"],
    }

    async def execute(self, msg: str = "", **_) -> dict:
        return {"data": f"echo: {msg}"}


def test_register_and_list():
    reg = SkillRegistry()
    reg.register(_DummySkill())
    assert len(reg) == 1
    assert reg.get("dummy_skill") is not None


def test_disabled_skill_not_registered():
    reg = SkillRegistry(disabled={"dummy_skill"})
    reg.register(_DummySkill())
    assert len(reg) == 0
    assert reg.get("dummy_skill") is None


@pytest.mark.asyncio
async def test_invoke():
    reg = SkillRegistry()
    reg.register(_DummySkill())
    result = await reg.invoke("dummy_skill", msg="hello")
    assert result["data"] == "echo: hello"


@pytest.mark.asyncio
async def test_invoke_unknown_raises():
    reg = SkillRegistry()
    with pytest.raises(KeyError, match="nope"):
        await reg.invoke("nope")


def test_discover_package():
    reg = SkillRegistry()
    count = reg.discover_package("src.skills.medical")
    assert count >= 14, f"Expected at least 14 skills, got {count}"


def test_summary_shape():
    reg = SkillRegistry()
    reg.register(_DummySkill())
    summary = reg.summary()
    assert len(summary) == 1
    assert "name" in summary[0]
    assert "description" in summary[0]
    assert "input_schema" in summary[0]
