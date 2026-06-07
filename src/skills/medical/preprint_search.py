"""bioRxiv / medRxiv preprint search via the Rxivist API."""
from __future__ import annotations

from typing import Any

from src.skills.base import Skill
from src.skills.medical._http import make_client

_BASE = "https://api.biorxiv.org/details"


class PreprintSearch(Skill):
    name = "preprint_search"
    description = (
        "Search bioRxiv and medRxiv for preprints (not yet peer-reviewed) on a rare disease "
        "or treatment. Preprints often reveal cutting-edge findings months before journal "
        "publication. Clearly labelled as preprints — not yet peer-reviewed."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Topic to search (e.g. 'Batten disease gene therapy')",
            },
            "server": {
                "type": "string",
                "description": "'medrxiv' for clinical/medical preprints, 'biorxiv' for basic science, or 'both'",
                "enum": ["medrxiv", "biorxiv", "both"],
            },
            "max_results": {
                "type": "integer",
                "description": "Number of preprints to return (1-15, default 6)",
            },
        },
        "required": ["query"],
    }

    async def execute(
        self,
        query: str,
        server: str = "both",
        max_results: int = 6,
        **_: Any,
    ) -> dict[str, Any]:
        max_results = min(max(1, max_results), 15)
        servers = ["medrxiv", "biorxiv"] if server == "both" else [server]
        all_results = []

        async with make_client() as client:
            for srv in servers:
                # Biorxiv API: /details/{server}/{interval}/{cursor}/{format}
                # Use a 2-year window for recent results
                resp = await client.get(
                    f"{_BASE}/{srv}/2024-01-01/2026-12-31/0/json",
                )
                if resp.status_code != 200:
                    continue

                collection = resp.json().get("collection", [])
                # Filter by keyword in title/abstract
                kw = query.lower()
                for item in collection:
                    text = (item.get("title", "") + " " + item.get("abstract", "")).lower()
                    if any(word in text for word in kw.split()):
                        all_results.append({
                            "title": item.get("title"),
                            "authors": item.get("authors", "")[:200],
                            "abstract": item.get("abstract", "")[:400],
                            "date": item.get("date"),
                            "server": srv,
                            "doi": item.get("doi"),
                            "url": f"https://www.{srv}.org/content/{item.get('doi')}v{item.get('version', 1)}",
                        })
                        if len(all_results) >= max_results:
                            break

        all_results = all_results[:max_results]

        return {
            "data": all_results,
            "note": "These are preprints — findings have not yet completed peer review.",
            "sources": [
                {"name": "medRxiv", "url": "https://www.medrxiv.org"},
                {"name": "bioRxiv", "url": "https://www.biorxiv.org"},
            ],
        }
