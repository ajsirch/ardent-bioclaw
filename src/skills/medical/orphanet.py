"""Orphanet rare disease lookup via the Orphadata REST API."""
from __future__ import annotations

from typing import Any

from src.skills.base import Skill
from src.skills.medical._http import make_client

_BASE = "https://api.orphacode.org/EN/ClinicalEntity"


class OrphanetLookup(Skill):
    name = "orphanet_lookup"
    description = (
        "Look up a rare disease in the Orphanet database to retrieve its official name, "
        "Orphanet code (ORPHA number), prevalence, inheritance pattern, age of onset, "
        "and ICD/OMIM cross-references. Use this first for any rare disease query."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "disease_name": {
                "type": "string",
                "description": "Common or official name of the rare disease (e.g. 'Batten disease', 'Gaucher disease')",
            },
        },
        "required": ["disease_name"],
    }

    async def execute(self, disease_name: str, **_: Any) -> dict[str, Any]:
        async with make_client() as client:
            # Search by name
            resp = await client.get(
                f"{_BASE}/Name/{disease_name}",
                headers={"apiKey": "orphadata"},
            )
            if resp.status_code == 404 or not resp.content:
                # Fallback: approximate search
                resp = await client.get(
                    f"{_BASE}/ApproximateName/{disease_name}",
                    headers={"apiKey": "orphadata"},
                )

            if resp.status_code != 200:
                return {
                    "data": None,
                    "message": f"Orphanet returned status {resp.status_code} for '{disease_name}'",
                }

            payload = resp.json()
            # Orphadata returns a list; take the best match
            entries = payload if isinstance(payload, list) else [payload]
            results = []
            for entry in entries[:5]:
                results.append({
                    "orpha_code": entry.get("OrphaCode"),
                    "name": entry.get("Name"),
                    "prevalence": entry.get("Prevalence", {}).get("PrevalenceClass", {}).get("Name"),
                    "inheritance": [
                        i.get("Name") for i in entry.get("TypeOfInheritanceList", {}).get("TypeOfInheritance", [])
                    ],
                    "age_of_onset": [
                        a.get("Name") for a in entry.get("AverageAgeOfOnsetList", {}).get("AverageAgeOfOnset", [])
                    ],
                    "icd10": [
                        x.get("Code") for x in entry.get("ExternalReferenceList", {}).get("ExternalReference", [])
                        if x.get("Source") == "ICD-10"
                    ],
                    "omim_ids": [
                        x.get("Reference") for x in entry.get("ExternalReferenceList", {}).get("ExternalReference", [])
                        if x.get("Source") == "OMIM"
                    ],
                })

            return {
                "data": results,
                "sources": [{"name": "Orphanet", "url": f"https://www.orpha.net/en/disease/detail/{results[0]['orpha_code']}"}] if results else [],
            }
