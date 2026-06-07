"""PubMed literature search via NCBI E-utilities."""
from __future__ import annotations

from typing import Any

from src.config import get_settings
from src.skills.base import Skill
from src.skills.medical._http import make_client

_EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


class PubMedSearch(Skill):
    name = "pubmed_search"
    description = (
        "Search PubMed for peer-reviewed scientific literature on a rare disease, "
        "gene, or treatment. Returns article titles, authors, journal, publication date, "
        "and abstract. Best for understanding the current state of scientific knowledge."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "PubMed search query (e.g. 'Batten disease treatment 2024', 'CLN3 gene therapy')",
            },
            "max_results": {
                "type": "integer",
                "description": "Number of articles to return (1-20, default 8)",
            },
            "years_back": {
                "type": "integer",
                "description": "Limit to articles published in the last N years (default 5, max 20)",
            },
            "article_type": {
                "type": "string",
                "description": "Filter by article type",
                "enum": ["all", "review", "clinical_trial", "meta_analysis", "case_report"],
            },
        },
        "required": ["query"],
    }

    _TYPE_MAP = {
        "review": "Review[pt]",
        "clinical_trial": "Clinical Trial[pt]",
        "meta_analysis": "Meta-Analysis[pt]",
        "case_report": "Case Reports[pt]",
    }

    async def execute(
        self,
        query: str,
        max_results: int = 8,
        years_back: int = 5,
        article_type: str = "all",
        **_: Any,
    ) -> dict[str, Any]:
        settings = get_settings()
        max_results = min(max(1, max_results), 20)
        years_back = min(max(1, years_back), 20)

        term = f"({query})"
        if years_back:
            term += f' AND ("{2026 - years_back}/01/01"[Date - Publication] : "3000"[Date - Publication])'
        if article_type != "all" and article_type in self._TYPE_MAP:
            term += f" AND {self._TYPE_MAP[article_type]}"

        params: dict[str, Any] = {
            "db": "pubmed",
            "term": term,
            "retmode": "json",
            "retmax": max_results,
            "sort": "relevance",
            "usehistory": "y",
        }
        if settings.ncbi_api_key:
            params["api_key"] = settings.ncbi_api_key

        async with make_client() as client:
            search_resp = await client.get(f"{_EUTILS}/esearch.fcgi", params=params)
            search_resp.raise_for_status()
            search_data = search_resp.json().get("esearchresult", {})
            ids = search_data.get("idlist", [])

            if not ids:
                return {"data": [], "message": f"No PubMed articles found for '{query}'"}

            # Fetch summaries
            sum_params: dict[str, Any] = {
                "db": "pubmed",
                "id": ",".join(ids),
                "retmode": "json",
            }
            if settings.ncbi_api_key:
                sum_params["api_key"] = settings.ncbi_api_key

            sum_resp = await client.get(f"{_EUTILS}/esummary.fcgi", params=sum_params)
            sum_resp.raise_for_status()
            doc = sum_resp.json()

        articles = []
        for uid in doc.get("result", {}).get("uids", []):
            a = doc["result"].get(uid, {})
            authors = [auth.get("name") for auth in a.get("authors", [])[:4]]
            articles.append({
                "pmid": uid,
                "title": a.get("title"),
                "authors": authors,
                "journal": a.get("source"),
                "pub_date": a.get("pubdate"),
                "article_types": a.get("pubtype", []),
                "doi": next((id_obj.get("value") for id_obj in a.get("articleids", []) if id_obj.get("idtype") == "doi"), None),
                "url": f"https://pubmed.ncbi.nlm.nih.gov/{uid}/",
            })

        return {
            "data": articles,
            "total_found": search_data.get("count", len(articles)),
            "sources": [{"name": "PubMed", "url": f"https://pubmed.ncbi.nlm.nih.gov/?term={query}"}],
        }
