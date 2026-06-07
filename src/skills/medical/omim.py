"""OMIM gene/phenotype lookup via the OMIM API."""
from __future__ import annotations

from typing import Any

from src.config import get_settings
from src.skills.base import Skill
from src.skills.medical._http import make_client

_BASE = "https://api.omim.org/api"


class OmimLookup(Skill):
    name = "omim_lookup"
    description = (
        "Search OMIM (Online Mendelian Inheritance in Man) for gene-disease relationships, "
        "phenotype descriptions, inheritance modes, and allelic variant details. "
        "Ideal when you have a gene name or MIM number."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Disease name, gene symbol (e.g. 'CLN3'), or MIM number",
            },
            "include_clinical_synopsis": {
                "type": "boolean",
                "description": "Include detailed clinical features if available",
            },
        },
        "required": ["query"],
    }

    async def execute(self, query: str, include_clinical_synopsis: bool = False, **_: Any) -> dict[str, Any]:
        settings = get_settings()
        if not settings.omim_api_key:
            return {
                "data": None,
                "message": "OMIM_API_KEY is not configured. Request a free API key at https://www.omim.org/api",
            }

        includes = "text:description"
        if include_clinical_synopsis:
            includes += ",clinicalSynopsis"

        async with make_client() as client:
            resp = await client.get(
                f"{_BASE}/entry/search",
                params={
                    "search": query,
                    "include": includes,
                    "format": "json",
                    "limit": 5,
                    "apiKey": settings.omim_api_key,
                },
            )

        if resp.status_code != 200:
            return {"data": None, "message": f"OMIM API error {resp.status_code}"}

        payload = resp.json()
        entry_list = payload.get("omim", {}).get("searchResponse", {}).get("entryList", [])
        results = []
        for item in entry_list:
            entry = item.get("entry", {})
            results.append({
                "mim_number": entry.get("mimNumber"),
                "title": entry.get("titles", {}).get("preferredTitle"),
                "type": entry.get("mimType"),
                "description": (entry.get("textSectionList") or [{}])[0]
                    .get("textSection", {})
                    .get("textSectionContent", "")[:800],
                "gene_map": entry.get("geneMap", {}),
            })

        return {
            "data": results,
            "sources": [
                {"name": "OMIM", "url": f"https://omim.org/entry/{r['mim_number']}"}
                for r in results if r.get("mim_number")
            ],
        }
