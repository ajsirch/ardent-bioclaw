"""Rare disease specialist centres and expert finder."""
from __future__ import annotations

from typing import Any

from src.skills.base import Skill
from src.skills.medical._http import make_client

_GARD_BASE = "https://rarediseases.info.nih.gov/api/diseases"


class SpecialistFinder(Skill):
    name = "specialist_finder"
    description = (
        "Find specialist physicians, academic medical centres, and NIH-designated "
        "Undiagnosed Diseases Network (UDN) sites for a rare disease. "
        "Critical for patients who need expert care beyond their local hospital."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "disease_name": {
                "type": "string",
                "description": "Rare disease name to find specialists for",
            },
            "country": {
                "type": "string",
                "description": "Country to prioritise (default 'US')",
            },
        },
        "required": ["disease_name"],
    }

    async def execute(self, disease_name: str, country: str = "US", **_: Any) -> dict[str, Any]:
        # NIH Clinical Center is always relevant for rare diseases in the US
        nih_clinical = {
            "name": "NIH Clinical Center",
            "type": "Federal research hospital",
            "description": "The NIH Clinical Center (Bethesda, MD) runs the most rare disease studies of any single institution. Patients can self-refer to NIH studies.",
            "url": "https://clinicalcenter.nih.gov/rdr/",
            "how_to_access": "Search open studies at https://clinicaltrials.gov and apply directly, or call 1-800-411-1222",
        }

        udn_sites = {
            "name": "NIH Undiagnosed Diseases Network (UDN)",
            "type": "Undiagnosed rare disease network",
            "description": "For patients without a confirmed diagnosis after extensive evaluation. 12 clinical sites across the US with multidisciplinary expert teams.",
            "url": "https://undiagnosed.hms.harvard.edu",
            "how_to_apply": "Apply at https://undiagnosed.hms.harvard.edu/apply/",
        }

        nord_physician_guide = {
            "name": "NORD Physician Guide",
            "type": "Expert physician directory",
            "description": f"NORD maintains a directory of physicians specialising in rare diseases including {disease_name}.",
            "url": f"https://rarediseases.org/for-patients-and-families/find-a-physician/?search={disease_name}",
        }

        eurordis = {
            "name": "EURORDIS Expert Centres (European Rare Disease Reference Networks — ERNs)",
            "type": "European expert network",
            "description": "EU-funded networks of specialist centres for different rare disease groups. Free to access for EU residents; consultations also available internationally.",
            "url": "https://www.eurordis.org/european-reference-networks-erns/",
        }

        general_tips = [
            f"Search '{disease_name} specialist' + your country on the relevant patient advocacy organisation's website.",
            "Teaching hospitals and academic medical centres are far more likely to have rare disease expertise than community hospitals.",
            "Ask your diagnosis to be confirmed by a clinical geneticist if not already — they often know the leading specialists.",
            f"Search ClinicalTrials.gov for '{disease_name}' trials near you — the principal investigators are the field's experts.",
            "The NORD Rare Disease Advisory Group can help you find expert referrals: 203-744-0100.",
        ]

        resources = [nih_clinical, udn_sites, nord_physician_guide]
        if country.upper() not in ("US", "USA"):
            resources.append(eurordis)

        # Try to fetch GARD disease page for any listed specialists
        gard_specialists: list[dict] = []
        async with make_client() as client:
            resp = await client.get(
                _GARD_BASE,
                params={"name": disease_name, "synonymExact": "false"},
            )
            if resp.status_code == 200:
                results = resp.json()
                if results and isinstance(results, list):
                    gard_id = results[0].get("diseaseId")
                    if gard_id:
                        detail_resp = await client.get(f"{_GARD_BASE}/{gard_id}")
                        if detail_resp.status_code == 200:
                            detail = detail_resp.json()
                            for expert in detail.get("experts", []):
                                gard_specialists.append({
                                    "name": expert.get("name"),
                                    "institution": expert.get("institution"),
                                    "country": expert.get("country"),
                                    "url": expert.get("url"),
                                })

        return {
            "data": {
                "specialist_resources": resources,
                "gard_listed_experts": gard_specialists,
            },
            "tips": general_tips,
            "sources": [
                {"name": "NIH GARD", "url": f"https://rarediseases.info.nih.gov/diseases/search?q={disease_name}"},
                {"name": "NIH Clinical Center", "url": "https://clinicalcenter.nih.gov"},
            ],
        }
