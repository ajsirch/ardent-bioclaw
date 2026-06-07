from __future__ import annotations

import importlib
import importlib.util
import inspect
import pkgutil
import sys
from pathlib import Path
from typing import Any

from src.logging_config import get_logger
from src.skills.base import Skill

logger = get_logger(__name__)


class SkillRegistry:
    """
    Discovers, stores, and invokes skills.

    Lifecycle:
      1. `discover_package("src.skills.medical")` at startup — auto-loads all
         concrete Skill subclasses in that package.
      2. `register(skill_instance)` — add a skill at any time (used for dynamic
         hot-loading via POST /skills/register).
      3. `invoke(name, **kwargs)` — call a skill by slug.
    """

    def __init__(self, disabled: set[str] | None = None) -> None:
        self._skills: dict[str, Skill] = {}
        self._disabled = disabled or set()

    # ── Discovery ───────────────────────────────────────────────────────────

    def discover_package(self, package_name: str) -> int:
        """
        Import every module in `package_name` and register all concrete Skill
        subclasses found inside. Returns the count of newly registered skills.
        """
        try:
            package = importlib.import_module(package_name)
        except ModuleNotFoundError as exc:
            logger.error("registry.discover_import_failed", package=package_name, error=str(exc))
            return 0

        pkg_path = getattr(package, "__path__", [])
        count = 0
        for _finder, module_name, _is_pkg in pkgutil.walk_packages(
            pkg_path, prefix=f"{package_name}."
        ):
            try:
                mod = importlib.import_module(module_name)
            except Exception as exc:
                logger.warning("registry.module_import_failed", module=module_name, error=str(exc))
                continue

            for _attr_name, obj in inspect.getmembers(mod, inspect.isclass):
                if (
                    issubclass(obj, Skill)
                    and obj is not Skill
                    and not inspect.isabstract(obj)
                    and obj.__module__ == mod.__name__
                ):
                    try:
                        instance = obj()
                        self.register(instance)
                        count += 1
                    except Exception as exc:
                        logger.warning(
                            "registry.skill_init_failed", cls=obj.__name__, error=str(exc)
                        )

        logger.info("registry.discovered", package=package_name, count=count)
        return count

    def register(self, skill: Skill) -> None:
        if skill.name in self._disabled:
            logger.info("registry.skill_disabled", skill=skill.name)
            return
        if skill.name in self._skills:
            logger.warning("registry.skill_overwritten", skill=skill.name)
        self._skills[skill.name] = skill
        logger.info("registry.skill_registered", skill=skill.name)

    # ── Dynamic hot-load ─────────────────────────────────────────────────────

    def load_from_file(self, file_path: str, class_name: str | None = None) -> list[str]:
        """
        Load a Python file at runtime and register all Skill subclasses found in it.
        Returns the list of newly registered skill names.
        """
        path = Path(file_path).resolve()
        if not path.exists():
            raise FileNotFoundError(f"Skill file not found: {path}")

        module_name = f"_dynamic_skill_{path.stem}"
        spec = importlib.util.spec_from_file_location(module_name, path)
        if spec is None or spec.loader is None:
            raise ImportError(f"Cannot load spec from {path}")

        mod = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = mod
        spec.loader.exec_module(mod)  # type: ignore[union-attr]

        registered: list[str] = []
        for attr_name, obj in inspect.getmembers(mod, inspect.isclass):
            if class_name and attr_name != class_name:
                continue
            if (
                issubclass(obj, Skill)
                and obj is not Skill
                and not inspect.isabstract(obj)
            ):
                instance = obj()
                self.register(instance)
                registered.append(instance.name)

        return registered

    # ── Query / Invoke ───────────────────────────────────────────────────────

    def get(self, name: str) -> Skill | None:
        return self._skills.get(name)

    def all(self) -> list[Skill]:
        return list(self._skills.values())

    def summary(self) -> list[dict[str, Any]]:
        return [
            {
                "name": s.name,
                "description": s.description,
                "input_schema": s.input_schema,
            }
            for s in self._skills.values()
        ]

    async def invoke(self, name: str, **kwargs: Any) -> dict[str, Any]:
        skill = self._skills.get(name)
        if skill is None:
            raise KeyError(f"Unknown skill: {name!r}")
        return await skill.execute(**kwargs)

    def __len__(self) -> int:
        return len(self._skills)
