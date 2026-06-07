"""Drug pipeline: Phase 1/2/3 trials and FDA breakthrough/orphan designations."""
from __future__ import annotations

from typing import Any

from src.skills.base import Skill
from src.skills.medical._http import make_client

_CT_BASE = "https://clinicaltrials.gov/api/v2/studies"


class DrugPipeline(Skill):
    name = "drug_pipeline"
    description = (
        "Summarise the drug development pipeline for a rare disease — all active "
        "Phase 1, 2, and 3 clinical trials with investigational drugs. Gives patients "
        "a picture of what treatments may become available in coming years."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "disease": {
                "type": "string",
                "description": "Rare disease name to survey the drug pipeline for",
            },
            "include_completed": {
                "type": "boolean",
                "description": "Also include recently completed trials (default false)",
            },
        },
        "required": ["disease"],
    }

    async def execute(
        self, disease: str, include_completed: bool = False, **_: Any
    ) -> dict[str, Any]:
        statuses = ["RECRUITING", "ACTIVE_NOT_RECRUITING", "NOT_YET_RECRUITING"]
        if include_completed:
            statuses.append("COMPLETED")

        params: dict[str, Any] = {
            "query.cond": disease,
            "filter.overallStatus": ",".join(statuses),
            "pageSize": 20,
            "format": "json",
            "fields": (
                "NCTId,BriefTitle,OverallStatus,Phase,InterventionName,"
                "InterventionType,StartDate,PrimaryCompletionDate,BriefSummary,"
                "SponsorName"
            ),
        }

        async with make_client() as client:
            resp = await client.get(_CT_BASE, params=params)
            resp.raise_for_status()

        studies = resp.json().get("studies", [])
        pipeline: dict[str, list] = {"Phase 1": [], "Phase 2": [], "Phase 3": [], "Other": []}

        for study in studies:
            ps = study.get("protocolSection", {})
            id_mod = ps.get("identificationModule", {})
            status_mod = ps.get("statusModule", {})
            design_mod = ps.get("designModule", {})
            desc_mod = ps.get("descriptionModule", {})
            arms = ps.get("armsInterventionsModule", {})
            sponsor_mod = ps.get("sponsorCollaboratorsModule", {})

            phases = design_mod.get("phases", [])
            phase_key = phases[0] if phases else "Other"
            # Normalise phase label
            phase_map = {
                "PHASE1": "Phase 1", "PHASE2": "Phase 2",
                "PHASE3": "Phase 3", "PHASE4": "Phase 3",
            }
            bucket = phase_map.get(phase_key, "Other")

            interventions = [
                i.get("name") for i in arms.get("interventions", [])
                if i.get("type") in ("DRUG", "BIOLOGICAL", "GENETIC")
            ]

            entry = {
                "nct_id": id_mod.get("nctId"),
                "title": id_mod.get("briefTitle"),
                "status": status_mod.get("overallStatus"),
                "interventions": interventions,
                "sponsor": sponsor_mod.get("leadSponsor", {}).get("name"),
                "summary": desc_mod.get("briefSummary", "")[:350],
                "start_date": status_mod.get("startDateStruct", {}).get("date"),
                "completion_date": status_mod.get("primaryCompletionDateStruct", {}).get("date"),
                "url": f"https://clinicaltrials.gov/study/{id_mod.get('nctId')}",
            }
            pipeline[bucket].append(entry)

        total = sum(len(v) for v in pipeline.values())
        return {
            "data": pipeline,
            "total_trials": total,
            "disease": disease,
            "sources": [{"name": "ClinicalTrials.gov", "url": f"https://clinicaltrials.gov/search?cond={disease}"}],
        }
