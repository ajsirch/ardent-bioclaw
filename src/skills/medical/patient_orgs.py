"""Patient advocacy organisations, support groups and registries via NORD and GARD."""
from __future__ import annotations

from typing import Any

from src.skills.base import Skill
from src.skills.medical._http import make_client

_GARD_BASE = "https://rarediseases.info.nih.gov/api/diseases"


class PatientOrgs(Skill):
    name = "patient_orgs"
    description = (
        "Find patient advocacy organisations, support groups, and disease-specific "
        "foundations for a rare disease via NIH GARD and NORD databases. "
        "Returns organisation names, descriptions, and websites. "
        "Critical for connecting patients with their community."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "disease_name": {
                "type": "string",
                "description": "Rare disease name (e.g. 'Niemann-Pick disease', 'Pompe disease')",
            },
        },
        "required": ["disease_name"],
    }

    async def execute(self, disease_name: str, **_: Any) -> dict[str, Any]:
        async with make_client() as client:
            # GARD disease search
            resp = await client.get(
                _GARD_BASE,
                params={"name": disease_name, "synonymExact": "false"},
            )

        organisations = []
        gard_entry = None

        if resp.status_code == 200:
            results = resp.json()
            if results and isinstance(results, list):
                gard_entry = results[0]
                gard_id = gard_entry.get("diseaseId")

                # Fetch full disease detail for organisation links
                if gard_id:
                    async with make_client() as client:
                        detail_resp = await client.get(f"{_GARD_BASE}/{gard_id}")
                    if detail_resp.status_code == 200:
                        detail = detail_resp.json()
                        for org in detail.get("organizations", []):
                            organisations.append({
                                "name": org.get("name"),
                                "type": org.get("type"),
                                "description": org.get("description", "")[:300],
                                "url": org.get("url"),
                                "phone": org.get("phone"),
                                "email": org.get("email"),
                            })

        # Always include universal rare disease resources
        universal = [
            {
                "name": "National Organization for Rare Disorders (NORD)",
                "type": "National umbrella organisation",
                "description": "US-based advocacy for all rare disease patients; patient assistance programs, patient registries, and disease information.",
                "url": "https://rarediseases.org",
                "phone": "203-744-0100",
            },
            {
                "name": "NIH Genetic and Rare Diseases Information Center (GARD)",
                "type": "Government resource",
                "description": "Free health information service for rare and genetic diseases from the NIH.",
                "url": f"https://rarediseases.info.nih.gov/diseases/search?q={disease_name}",
            },
            {
                "name": "Global Genes",
                "type": "International rare disease advocacy",
                "description": "Connects rare disease patients worldwide; toolkit for starting patient advocacy.",
                "url": "https://globalgenes.org",
            },
            {
                "name": "Rare Diseases International (RDI)",
                "type": "International umbrella organisation",
                "description": "International alliance of rare disease patient organisations.",
                "url": "https://www.rarediseasesinternational.org",
            },
        ]

        return {
            "data": {
                "disease_specific": organisations,
                "universal_resources": universal,
            },
            "gard_id": gard_entry.get("diseaseId") if gard_entry else None,
            "sources": [
                {"name": "NIH GARD", "url": f"https://rarediseases.info.nih.gov/diseases/search?q={disease_name}"},
                {"name": "NORD", "url": f"https://rarediseases.org/search/?q={disease_name}"},
            ],
        }
