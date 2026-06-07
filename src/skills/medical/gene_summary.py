"""NCBI Gene summary and ClinVar variant summary via Entrez E-utilities."""
from __future__ import annotations

from typing import Any

import xmltodict

from src.config import get_settings
from src.skills.base import Skill
from src.skills.medical._http import make_client

_EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


class GeneSummary(Skill):
    name = "gene_summary"
    description = (
        "Retrieve a plain-language summary of a gene from NCBI Gene, including its "
        "function, chromosomal location, and associated conditions. "
        "Use when the user mentions a specific gene symbol like BRCA1, CLN3, or FBN1."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "gene_symbol": {
                "type": "string",
                "description": "Official HGNC gene symbol (e.g. 'CLN3', 'FBN1', 'HEXA')",
            },
            "organism": {
                "type": "string",
                "description": "Organism name, defaults to 'Homo sapiens'",
            },
        },
        "required": ["gene_symbol"],
    }

    async def execute(self, gene_symbol: str, organism: str = "Homo sapiens", **_: Any) -> dict[str, Any]:
        settings = get_settings()
        params: dict[str, Any] = {
            "db": "gene",
            "term": f"{gene_symbol}[Gene Name] AND {organism}[Organism]",
            "retmode": "json",
            "retmax": 1,
        }
        if settings.ncbi_api_key:
            params["api_key"] = settings.ncbi_api_key

        async with make_client() as client:
            # Step 1: search for gene ID
            search_resp = await client.get(f"{_EUTILS}/esearch.fcgi", params=params)
            search_resp.raise_for_status()
            ids = search_resp.json().get("esearchresult", {}).get("idlist", [])
            if not ids:
                return {"data": None, "message": f"No NCBI Gene entry found for '{gene_symbol}'"}

            gene_id = ids[0]

            # Step 2: fetch summary
            fetch_params: dict[str, Any] = {
                "db": "gene",
                "id": gene_id,
                "retmode": "xml",
            }
            if settings.ncbi_api_key:
                fetch_params["api_key"] = settings.ncbi_api_key

            fetch_resp = await client.get(f"{_EUTILS}/efetch.fcgi", params=fetch_params)
            fetch_resp.raise_for_status()
            data = xmltodict.parse(fetch_resp.text)

        entrezgene = data.get("Entrezgene-Set", {}).get("Entrezgene", {})
        if isinstance(entrezgene, list):
            entrezgene = entrezgene[0]

        summary = entrezgene.get("Entrezgene_summary", "No summary available.")
        gene_info = entrezgene.get("Entrezgene_gene", {}).get("Gene-ref", {})
        locus = entrezgene.get("Entrezgene_locus", [])
        chromosome = ""
        if isinstance(locus, list) and locus:
            chromosome = locus[0].get("Gene-commentary_label", "")

        return {
            "data": {
                "gene_id": gene_id,
                "symbol": gene_info.get("Gene-ref_locus", gene_symbol),
                "full_name": gene_info.get("Gene-ref_desc", ""),
                "chromosome": chromosome,
                "summary": summary,
            },
            "sources": [{"name": "NCBI Gene", "url": f"https://www.ncbi.nlm.nih.gov/gene/{gene_id}"}],
        }
