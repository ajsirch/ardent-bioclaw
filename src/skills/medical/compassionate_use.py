"""FDA Expanded Access (compassionate use) program search."""
from __future__ import annotations

from typing import Any

from src.skills.base import Skill
from src.skills.medical._http import make_client

_CT_BASE = "https://clinicaltrials.gov/api/v2/studies"


class CompassionateUse(Skill):
    name = "compassionate_use"
    description = (
        "Find FDA Expanded Access (compassionate use) programs for a disease or drug. "
        "These allow patients without other options to access investigational treatments "
        "outside of a clinical trial. Returns program type, eligibility hints, and contacts."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "disease_or_drug": {
                "type": "string",
                "description": "Disease name or investigational drug name to search expanded access programs",
            },
        },
        "required": ["disease_or_drug"],
    }

    async def execute(self, disease_or_drug: str, **_: Any) -> dict[str, Any]:
        # Expanded Access studies are a study type in ClinicalTrials.gov
        params: dict[str, Any] = {
            "query.cond": disease_or_drug,
            "filter.studyType": "EXPANDED_ACCESS",
            "pageSize": 10,
            "format": "json",
            "fields": (
                "NCTId,BriefTitle,OverallStatus,ExpandedAccessTypes,"
                "CentralContactName,CentralContactEMail,CentralContactPhone,"
                "BriefSummary,EligibilityCriteria,LocationCountry"
            ),
        }

        async with make_client() as client:
            resp = await client.get(_CT_BASE, params=params)
            resp.raise_for_status()

        studies = resp.json().get("studies", [])
        programs = []
        for study in studies:
            ps = study.get("protocolSection", {})
            id_mod = ps.get("identificationModule", {})
            status_mod = ps.get("statusModule", {})
            contacts_mod = ps.get("contactsLocationsModule", {})
            desc_mod = ps.get("descriptionModule", {})
            elig_mod = ps.get("eligibilityModule", {})

            central = (contacts_mod.get("centralContacts") or [{}])[0]
            locs = contacts_mod.get("locations") or []
            countries = list({loc.get("country") for loc in locs if loc.get("country")})

            programs.append({
                "nct_id": id_mod.get("nctId"),
                "title": id_mod.get("briefTitle"),
                "status": status_mod.get("overallStatus"),
                "summary": desc_mod.get("briefSummary", "")[:400],
                "eligibility_hint": elig_mod.get("eligibilityCriteria", "")[:400],
                "countries": countries,
                "contact_name": central.get("name"),
                "contact_email": central.get("email"),
                "contact_phone": central.get("phone"),
                "url": f"https://clinicaltrials.gov/study/{id_mod.get('nctId')}",
            })

        how_to_apply = (
            "To request compassionate use: (1) Speak with your treating physician — "
            "the request must come from a licensed doctor, not the patient directly. "
            "(2) Contact the drug manufacturer directly. "
            "(3) Your doctor submits an Investigational New Drug (IND) application to the FDA. "
            "FDA typically responds to emergency requests within 24 hours. "
            "More info: https://www.fda.gov/patients/learn-about-expanded-access-and-other-treatment-options"
        )

        return {
            "data": programs,
            "how_to_apply": how_to_apply,
            "sources": [
                {"name": "ClinicalTrials.gov (Expanded Access)", "url": f"https://clinicaltrials.gov/search?cond={disease_or_drug}&studyType=EXPANDED_ACCESS"},
                {"name": "FDA Expanded Access", "url": "https://www.fda.gov/patients/learn-about-expanded-access-and-other-treatment-options"},
            ],
        }
