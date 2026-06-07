"""NIH RePORTER — active funded research projects."""
from __future__ import annotations

from typing import Any

from src.skills.base import Skill
from src.skills.medical._http import make_client

_BASE = "https://api.reporter.nih.gov/v2/projects/search"


class NihReporter(Skill):
    name = "nih_reporter"
    description = (
        "Search NIH RePORTER for active federally-funded research projects on a rare disease. "
        "Shows which universities, hospitals, and institutes are currently funded to study "
        "the disease — a good indicator of the research momentum behind it."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "disease": {
                "type": "string",
                "description": "Rare disease name or keyword to search funded research",
            },
            "max_results": {
                "type": "integer",
                "description": "Number of projects to return (1-15, default 8)",
            },
            "active_only": {
                "type": "boolean",
                "description": "Only return currently active projects (default true)",
            },
        },
        "required": ["disease"],
    }

    async def execute(
        self,
        disease: str,
        max_results: int = 8,
        active_only: bool = True,
        **_: Any,
    ) -> dict[str, Any]:
        max_results = min(max(1, max_results), 15)

        payload: dict[str, Any] = {
            "criteria": {
                "project_terms_and_logic": [disease],
            },
            "include_fields": [
                "ProjectTitle", "AbstractText", "Organization", "PrincipalInvestigators",
                "FiscalYear", "AwardAmount", "ProjectStartDate", "ProjectEndDate",
                "AgencyCode", "Terms",
            ],
            "offset": 0,
            "limit": max_results,
            "sort_field": "fiscal_year",
            "sort_order": "desc",
        }
        if active_only:
            payload["criteria"]["project_status"] = "active"

        async with make_client() as client:
            resp = await client.post(_BASE, json=payload)
            resp.raise_for_status()

        data = resp.json()
        projects = []
        for item in data.get("results", []):
            pis = item.get("principal_investigators", [])
            projects.append({
                "title": item.get("project_title"),
                "abstract": (item.get("abstract_text") or "")[:500],
                "organization": item.get("organization", {}).get("org_name"),
                "pi_names": [f"{pi.get('first_name', '')} {pi.get('last_name', '')}".strip() for pi in pis[:3]],
                "agency": item.get("agency_code"),
                "fiscal_year": item.get("fiscal_year"),
                "award_amount": item.get("award_amount"),
                "start_date": item.get("project_start_date"),
                "end_date": item.get("project_end_date"),
            })

        return {
            "data": projects,
            "total_found": data.get("meta", {}).get("total", len(projects)),
            "sources": [{"name": "NIH RePORTER", "url": f"https://reporter.nih.gov/search/{disease}"}],
        }
