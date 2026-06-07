"""ClinVar variant lookup via NCBI E-utilities."""
from __future__ import annotations

from typing import Any

from src.config import get_settings
from src.skills.base import Skill
from src.skills.medical._http import make_client

_EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


class ClinVarVariants(Skill):
    name = "clinvar_variants"
    description = (
        "Search ClinVar for known pathogenic or likely-pathogenic variants associated "
        "with a gene or disease. Returns variant names, clinical significance, review "
        "status, and conditions. Useful when a patient has a specific genetic finding."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Gene symbol (e.g. 'CLN3') or disease name to search ClinVar",
            },
            "significance_filter": {
                "type": "string",
                "description": "Limit to specific significance: 'pathogenic', 'likely_pathogenic', or 'all' (default)",
                "enum": ["all", "pathogenic", "likely_pathogenic"],
            },
            "max_results": {
                "type": "integer",
                "description": "Maximum number of variants to return (1-20, default 10)",
            },
        },
        "required": ["query"],
    }

    async def execute(
        self,
        query: str,
        significance_filter: str = "all",
        max_results: int = 10,
        **_: Any,
    ) -> dict[str, Any]:
        settings = get_settings()
        max_results = min(max(1, max_results), 20)

        term = query
        if significance_filter == "pathogenic":
            term += ' AND "pathogenic"[Clinical significance]'
        elif significance_filter == "likely_pathogenic":
            term += ' AND "likely pathogenic"[Clinical significance]'

        params: dict[str, Any] = {
            "db": "clinvar",
            "term": term,
            "retmode": "json",
            "retmax": max_results,
        }
        if settings.ncbi_api_key:
            params["api_key"] = settings.ncbi_api_key

        async with make_client() as client:
            search_resp = await client.get(f"{_EUTILS}/esearch.fcgi", params=params)
            search_resp.raise_for_status()
            result = search_resp.json().get("esearchresult", {})
            ids = result.get("idlist", [])

            if not ids:
                return {"data": [], "message": f"No ClinVar variants found for '{query}'"}

            # Fetch variant summaries in one call
            summary_params: dict[str, Any] = {
                "db": "clinvar",
                "id": ",".join(ids),
                "retmode": "json",
            }
            if settings.ncbi_api_key:
                summary_params["api_key"] = settings.ncbi_api_key

            sum_resp = await client.get(f"{_EUTILS}/esummary.fcgi", params=summary_params)
            sum_resp.raise_for_status()
            doc = sum_resp.json()

        variants = []
        uids = doc.get("result", {}).get("uids", [])
        for uid in uids:
            v = doc["result"].get(uid, {})
            variants.append({
                "clinvar_id": uid,
                "title": v.get("title"),
                "clinical_significance": v.get("clinical_significance", {}).get("description"),
                "review_status": v.get("clinical_significance", {}).get("review_status"),
                "gene": v.get("gene_sort"),
                "variant_type": v.get("obj_type"),
                "conditions": [
                    t.get("str") for t in v.get("trait_set", [])
                ],
            })

        return {
            "data": variants,
            "total_found": result.get("count", len(variants)),
            "sources": [{"name": "ClinVar", "url": f"https://www.ncbi.nlm.nih.gov/clinvar/?term={query}"}],
        }
