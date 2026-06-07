"""Gene therapy and CRISPR clinical trial tracker."""
from __future__ import annotations

from typing import Any

from src.skills.base import Skill
from src.skills.medical._http import make_client

_CT_BASE = "https://clinicaltrials.gov/api/v2/studies"


class GeneTherapyTracker(Skill):
    name = "gene_therapy_tracker"
    description = (
        "Find gene therapy, gene editing (CRISPR/Cas9), antisense oligonucleotide, "
        "RNA therapy, and cell therapy clinical trials for a rare disease. "
        "These represent the frontier of potential cures for genetic conditions."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "disease": {
                "type": "string",
                "description": "Rare disease or gene symbol to search for gene therapy trials",
            },
            "therapy_type": {
                "type": "string",
                "description": "Type of genetic therapy to filter for",
                "enum": ["all", "gene_therapy", "crispr", "aso", "rna_therapy", "cell_therapy"],
            },
        },
        "required": ["disease"],
    }

    _THERAPY_KEYWORDS = {
        "gene_therapy": "gene therapy OR viral vector OR AAV OR adeno-associated",
        "crispr": "CRISPR OR Cas9 OR gene editing OR base editing",
        "aso": "antisense oligonucleotide OR ASO OR mRNA splicing",
        "rna_therapy": "siRNA OR mRNA therapy OR RNA interference OR RNAi",
        "cell_therapy": "cell therapy OR stem cell OR CAR-T OR ex vivo",
    }

    async def execute(
        self, disease: str, therapy_type: str = "all", **_: Any
    ) -> dict[str, Any]:
        if therapy_type != "all" and therapy_type in self._THERAPY_KEYWORDS:
            query = f"{disease} AND ({self._THERAPY_KEYWORDS[therapy_type]})"
        else:
            all_kw = " OR ".join(self._THERAPY_KEYWORDS.values())
            query = f"{disease} AND ({all_kw})"

        params: dict[str, Any] = {
            "query.cond": query,
            "pageSize": 15,
            "format": "json",
            "fields": (
                "NCTId,BriefTitle,OverallStatus,Phase,InterventionName,"
                "InterventionType,BriefSummary,SponsorName,StartDate"
            ),
        }

        async with make_client() as client:
            resp = await client.get(_CT_BASE, params=params)
            resp.raise_for_status()

        studies = resp.json().get("studies", [])
        trials = []
        for study in studies:
            ps = study.get("protocolSection", {})
            id_mod = ps.get("identificationModule", {})
            status_mod = ps.get("statusModule", {})
            design_mod = ps.get("designModule", {})
            desc_mod = ps.get("descriptionModule", {})
            arms = ps.get("armsInterventionsModule", {})
            sponsor_mod = ps.get("sponsorCollaboratorsModule", {})

            interventions = [
                {"name": i.get("name"), "type": i.get("type")}
                for i in arms.get("interventions", [])
            ]

            trials.append({
                "nct_id": id_mod.get("nctId"),
                "title": id_mod.get("briefTitle"),
                "status": status_mod.get("overallStatus"),
                "phase": design_mod.get("phases", []),
                "interventions": interventions,
                "sponsor": sponsor_mod.get("leadSponsor", {}).get("name"),
                "summary": desc_mod.get("briefSummary", "")[:400],
                "start_date": status_mod.get("startDateStruct", {}).get("date"),
                "url": f"https://clinicaltrials.gov/study/{id_mod.get('nctId')}",
            })

        return {
            "data": trials,
            "note": "Gene therapies in trials are experimental. Results vary by disease and individual.",
            "sources": [
                {"name": "ClinicalTrials.gov", "url": f"https://clinicaltrials.gov/search?cond={disease}"},
            ],
        }
