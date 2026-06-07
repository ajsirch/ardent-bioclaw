"""ClinicalTrials.gov search via the v2 REST API."""
from __future__ import annotations

from typing import Any

from src.skills.base import Skill
from src.skills.medical._http import make_client

_BASE = "https://clinicaltrials.gov/api/v2/studies"


class ClinicalTrials(Skill):
    name = "clinical_trials"
    description = (
        "Search ClinicalTrials.gov for clinical studies related to a rare disease. "
        "Returns trial title, status, phase, intervention, eligibility criteria summary, "
        "location, and contact information. Prioritises recruiting studies by default."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "disease": {
                "type": "string",
                "description": "Disease or condition to search for (e.g. 'Batten disease', 'CLN3')",
            },
            "status": {
                "type": "string",
                "description": "Recruitment status filter",
                "enum": ["RECRUITING", "NOT_YET_RECRUITING", "ACTIVE_NOT_RECRUITING", "ALL"],
            },
            "phase": {
                "type": "string",
                "description": "Trial phase filter (e.g. 'PHASE1', 'PHASE2', 'PHASE3', or 'ALL')",
            },
            "max_results": {
                "type": "integer",
                "description": "Number of trials to return (1-20, default 10)",
            },
        },
        "required": ["disease"],
    }

    async def execute(
        self,
        disease: str,
        status: str = "RECRUITING",
        phase: str = "ALL",
        max_results: int = 10,
        **_: Any,
    ) -> dict[str, Any]:
        max_results = min(max(1, max_results), 20)

        params: dict[str, Any] = {
            "query.cond": disease,
            "pageSize": max_results,
            "format": "json",
            "fields": (
                "NCTId,BriefTitle,OverallStatus,Phase,Condition,"
                "InterventionName,EligibilityCriteria,LocationCity,"
                "LocationCountry,CentralContactName,CentralContactPhone,"
                "CentralContactEMail,StartDate,PrimaryCompletionDate,BriefSummary"
            ),
        }
        if status != "ALL":
            params["filter.overallStatus"] = status
        if phase != "ALL":
            params["filter.phase"] = phase

        async with make_client() as client:
            resp = await client.get(_BASE, params=params)
            resp.raise_for_status()

        studies_raw = resp.json().get("studies", [])
        trials = []
        for study in studies_raw:
            ps = study.get("protocolSection", {})
            id_mod = ps.get("identificationModule", {})
            status_mod = ps.get("statusModule", {})
            design_mod = ps.get("designModule", {})
            elig_mod = ps.get("eligibilityModule", {})
            contacts_mod = ps.get("contactsLocationsModule", {})
            desc_mod = ps.get("descriptionModule", {})

            central = (contacts_mod.get("centralContacts") or [{}])[0]
            locs = contacts_mod.get("locations") or []
            countries = list({loc.get("country") for loc in locs if loc.get("country")})

            trials.append({
                "nct_id": id_mod.get("nctId"),
                "title": id_mod.get("briefTitle"),
                "status": status_mod.get("overallStatus"),
                "phase": design_mod.get("phases", []),
                "summary": desc_mod.get("briefSummary", "")[:500],
                "eligibility_summary": elig_mod.get("eligibilityCriteria", "")[:500],
                "countries": countries,
                "contact_name": central.get("name"),
                "contact_email": central.get("email"),
                "contact_phone": central.get("phone"),
                "start_date": status_mod.get("startDateStruct", {}).get("date"),
                "primary_completion": status_mod.get("primaryCompletionDateStruct", {}).get("date"),
                "url": f"https://clinicaltrials.gov/study/{id_mod.get('nctId')}",
            })

        return {
            "data": trials,
            "total_returned": len(trials),
            "sources": [{"name": "ClinicalTrials.gov", "url": f"https://clinicaltrials.gov/search?cond={disease}"}],
        }
