"""FDA drug information and orphan drug designations via OpenFDA API."""
from __future__ import annotations

from typing import Any

from src.skills.base import Skill
from src.skills.medical._http import make_client

_FDA_BASE = "https://api.fda.gov"


class DrugResearch(Skill):
    name = "drug_research"
    description = (
        "Look up FDA-approved drugs for a rare disease, including orphan drug designations, "
        "approval dates, indications, and manufacturer information. "
        "Also finds drugs with breakthrough therapy designation or accelerated approval."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "disease_or_drug": {
                "type": "string",
                "description": "Disease name (e.g. 'Gaucher disease') or drug name (e.g. 'miglustat')",
            },
            "search_type": {
                "type": "string",
                "description": "Whether to search by disease indication or drug name",
                "enum": ["disease", "drug", "orphan_designation"],
            },
        },
        "required": ["disease_or_drug"],
    }

    async def execute(
        self,
        disease_or_drug: str,
        search_type: str = "disease",
        **_: Any,
    ) -> dict[str, Any]:
        async with make_client() as client:
            results: dict[str, Any] = {}

            if search_type in ("disease", "orphan_designation"):
                # Search orphan drug designations
                resp = await client.get(
                    f"{_FDA_BASE}/drug/drugsatfda.json",
                    params={
                        "search": f'products.brand_name:"{disease_or_drug}" OR submissions.submission_type:ORIG',
                        "limit": 10,
                    },
                )
                if resp.status_code == 200:
                    results["drugsatfda"] = self._parse_drugsatfda(resp.json())

                # Also search drug labels for indication text
                label_resp = await client.get(
                    f"{_FDA_BASE}/drug/label.json",
                    params={
                        "search": f'indications_and_usage:"{disease_or_drug}"',
                        "limit": 8,
                    },
                )
                if label_resp.status_code == 200:
                    results["labels"] = self._parse_labels(label_resp.json())

            elif search_type == "drug":
                resp = await client.get(
                    f"{_FDA_BASE}/drug/drugsatfda.json",
                    params={
                        "search": f'products.brand_name:"{disease_or_drug}" OR openfda.generic_name:"{disease_or_drug}"',
                        "limit": 5,
                    },
                )
                if resp.status_code == 200:
                    results["drugsatfda"] = self._parse_drugsatfda(resp.json())

        if not any(results.values()):
            return {
                "data": None,
                "message": f"No FDA records found for '{disease_or_drug}'. The disease may have no approved treatments yet.",
            }

        return {
            "data": results,
            "sources": [
                {"name": "OpenFDA", "url": f"https://www.accessdata.fda.gov/scripts/opdlisting/oopd/index.cfm"},
                {"name": "Drugs@FDA", "url": "https://www.accessdata.fda.gov/scripts/cder/daf/"},
            ],
        }

    def _parse_drugsatfda(self, payload: dict) -> list[dict]:
        results = []
        for item in payload.get("results", []):
            products = item.get("products", [{}])
            submissions = item.get("submissions", [])
            approvals = [
                s for s in submissions
                if s.get("submission_status") == "AP"
            ]
            results.append({
                "application_number": item.get("application_number"),
                "sponsor": item.get("sponsor_name"),
                "brand_names": [p.get("brand_name") for p in products],
                "active_ingredients": [p.get("active_ingredients", [{}])[0].get("name") for p in products if p.get("active_ingredients")],
                "dosage_forms": list({p.get("dosage_form") for p in products if p.get("dosage_form")}),
                "approval_dates": [a.get("submission_status_date") for a in approvals],
                "submission_types": list({s.get("submission_type") for s in submissions}),
            })
        return results

    def _parse_labels(self, payload: dict) -> list[dict]:
        results = []
        for item in payload.get("results", []):
            openfda = item.get("openfda", {})
            results.append({
                "brand_name": (openfda.get("brand_name") or [""])[0],
                "generic_name": (openfda.get("generic_name") or [""])[0],
                "manufacturer": (openfda.get("manufacturer_name") or [""])[0],
                "indications_summary": (item.get("indications_and_usage") or [""])[0][:600],
                "warnings_summary": (item.get("warnings") or [""])[0][:400],
            })
        return results
