"""Patient registry discovery — how to join and why it matters."""
from __future__ import annotations

from typing import Any

from src.skills.base import Skill
from src.skills.medical._http import make_client

_CT_BASE = "https://clinicaltrials.gov/api/v2/studies"


class PatientRegistries(Skill):
    name = "patient_registries"
    description = (
        "Find patient registries for a rare disease and explain how to join them. "
        "Patient registries collect natural history data that is essential for drug "
        "development; joining one may also give access to research opportunities and "
        "expert clinicians. Returns registry names, sponsoring organisations, and enrollment links."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "disease_name": {
                "type": "string",
                "description": "Rare disease name to find patient registries for",
            },
        },
        "required": ["disease_name"],
    }

    async def execute(self, disease_name: str, **_: Any) -> dict[str, Any]:
        # Patient registries are often listed in ClinicalTrials.gov as observational studies
        params: dict[str, Any] = {
            "query.cond": disease_name,
            "query.term": "patient registry OR natural history",
            "filter.studyType": "OBSERVATIONAL",
            "filter.overallStatus": "RECRUITING,ENROLLING_BY_INVITATION",
            "pageSize": 10,
            "format": "json",
            "fields": (
                "NCTId,BriefTitle,OverallStatus,BriefSummary,"
                "CentralContactName,CentralContactEMail,SponsorName,LocationCountry"
            ),
        }

        async with make_client() as client:
            resp = await client.get(_CT_BASE, params=params)
            resp.raise_for_status()

        studies = resp.json().get("studies", [])
        registries = []
        for study in studies:
            ps = study.get("protocolSection", {})
            id_mod = ps.get("identificationModule", {})
            status_mod = ps.get("statusModule", {})
            contacts_mod = ps.get("contactsLocationsModule", {})
            desc_mod = ps.get("descriptionModule", {})
            sponsor_mod = ps.get("sponsorCollaboratorsModule", {})

            central = (contacts_mod.get("centralContacts") or [{}])[0]
            locs = contacts_mod.get("locations") or []
            countries = list({loc.get("country") for loc in locs if loc.get("country")})

            registries.append({
                "nct_id": id_mod.get("nctId"),
                "name": id_mod.get("briefTitle"),
                "status": status_mod.get("overallStatus"),
                "description": desc_mod.get("briefSummary", "")[:400],
                "sponsor": sponsor_mod.get("leadSponsor", {}).get("name"),
                "countries": countries,
                "contact_email": central.get("email"),
                "contact_phone": central.get("phone"),
                "enrollment_url": f"https://clinicaltrials.gov/study/{id_mod.get('nctId')}",
            })

        why_register = (
            "Why join a patient registry? Registries collect natural history data that "
            "helps researchers understand your disease's progression, find patterns, and "
            "design better clinical trials. Many trials require registry data for eligibility. "
            "Joining is usually free, may be done remotely, and can connect you with leading "
            "specialists. Your data is anonymised and protected under privacy regulations."
        )

        return {
            "data": registries,
            "why_join": why_register,
            "sources": [
                {"name": "ClinicalTrials.gov Registries", "url": f"https://clinicaltrials.gov/search?cond={disease_name}&studyType=OBS"},
                {"name": "NORD Patient Registry", "url": "https://rarediseases.org/nord-patient-registry/"},
            ],
        }
