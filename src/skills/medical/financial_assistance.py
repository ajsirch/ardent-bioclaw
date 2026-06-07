"""Financial assistance programs for rare disease patients."""
from __future__ import annotations

from typing import Any

from src.skills.base import Skill

# This skill uses curated static data augmented with search context since
# there is no single open API for all rare disease financial assistance.
# It surfaces the authoritative programs and instructs users how to search further.


class FinancialAssistance(Skill):
    name = "financial_assistance"
    description = (
        "Find financial assistance programs for rare disease patients — including "
        "co-pay assistance, free drug programs, travel grants, and insurance guidance. "
        "Returns program names, eligibility summary, and how to apply."
    )
    input_schema = {
        "type": "object",
        "properties": {
            "disease_name": {
                "type": "string",
                "description": "Rare disease name to find financial assistance for",
            },
            "country": {
                "type": "string",
                "description": "Country for assistance programs (default 'US')",
            },
        },
        "required": ["disease_name"],
    }

    async def execute(self, disease_name: str, country: str = "US", **_: Any) -> dict[str, Any]:
        disease_lower = disease_name.lower()

        us_programs = [
            {
                "name": "NORD Patient Assistance Programs",
                "type": "Disease-specific grants and co-pay assistance",
                "description": "NORD administers patient assistance programs for many rare diseases. Check if your disease is covered.",
                "eligibility": "US residents with financial need; varies by program",
                "url": f"https://rarediseases.org/patient-assistance-programs/?s={disease_lower}",
                "phone": "203-744-0100",
            },
            {
                "name": "NeedyMeds",
                "type": "Drug cost assistance database",
                "description": "Comprehensive database of patient assistance programs by drug or condition.",
                "eligibility": "Varies by program",
                "url": f"https://www.needymeds.org/pap?lang=en&form=disease&name={disease_lower}",
            },
            {
                "name": "RxAssist",
                "type": "Pharmaceutical patient assistance programs",
                "description": "Directory of manufacturer patient assistance programs for free or reduced-cost drugs.",
                "eligibility": "Uninsured or underinsured US residents",
                "url": "https://www.rxassist.org",
            },
            {
                "name": "Patient Advocate Foundation (PAF)",
                "type": "Financial aid and case management",
                "description": "Provides case management, financial aid, and co-pay relief for chronic and rare disease patients.",
                "eligibility": "US residents; income-based",
                "url": "https://www.patientadvocate.org",
                "phone": "1-800-532-5274",
            },
            {
                "name": "HealthWell Foundation",
                "type": "Co-pay and premium assistance",
                "description": "Helps insured patients with out-of-pocket costs for specialty medications. Check open disease funds.",
                "eligibility": "Insured US residents; income and diagnosis based",
                "url": f"https://www.healthwellfoundation.org/fund/search/?q={disease_lower}",
            },
            {
                "name": "CancerCare Co-Payment Assistance Foundation",
                "type": "Co-pay assistance (oncology rare diseases)",
                "description": "For rare oncology conditions — provides co-pay assistance for treatment.",
                "eligibility": "Cancer/oncology diagnosis",
                "url": "https://www.cancercare.org/co_payment",
            },
            {
                "name": "Manufacturer Patient Assistance Programs",
                "type": "Free drug from manufacturer",
                "description": "Most rare disease drug manufacturers offer free or reduced-cost drug programs for uninsured/underinsured patients. Contact the drug manufacturer directly.",
                "eligibility": "Varies; typically uninsured or financial hardship",
                "url": "https://www.needymeds.org",
            },
        ]

        international_programs = [
            {
                "name": "Eurordis Rare Disease Patient Support",
                "type": "European rare disease support",
                "url": "https://www.eurordis.org",
            },
            {
                "name": "Rare Diseases International",
                "type": "Global patient support network",
                "url": "https://www.rarediseasesinternational.org",
            },
        ]

        insurance_tips = [
            "Request a 'prior authorization' from your insurer with a letter of medical necessity from your specialist.",
            "If denied, file an appeal — rare disease drugs are often approved on appeal with clinical documentation.",
            "Ask your hospital's financial counsellor or social worker; many have dedicated rare disease navigators.",
            "Contact your state insurance commissioner if you believe you are being unlawfully denied coverage.",
            "Academic medical centres often have patient navigators who specialise in rare disease insurance battles.",
        ]

        programs = us_programs if country.upper() in ("US", "USA") else us_programs + international_programs

        return {
            "data": programs,
            "insurance_tips": insurance_tips,
            "note": f"Programs above are for '{disease_name}'. Always verify eligibility and current availability directly with each organisation as programs open and close.",
            "sources": [
                {"name": "NORD Patient Assistance", "url": "https://rarediseases.org/patient-assistance-programs/"},
                {"name": "NeedyMeds", "url": "https://www.needymeds.org"},
            ],
        }
