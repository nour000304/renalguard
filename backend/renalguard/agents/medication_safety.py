"""Medication Safety Agent.

Checks the documented medication list against a small curated set of
kidney-related concerns. It only flags items for pharmacist/clinician review;
it never recommends starting, stopping, or changing a dose.
"""
from __future__ import annotations

from typing import Any, Optional

from .base import Agent, AgentFinding, AgentOutput, CaseContext

RULES: list[dict[str, Any]] = [
    {
        "code": "nsaid",
        "substrings": ["ibuprofen", "naproxen", "diclofenac", "indomethacin", "ketorolac",
                       "mefenamic", "piroxicam", "celecoxib", "etoricoxib", "nimesulide"],
        "title": "NSAID in a CKD context",
        "rationale": "Nonsteroidal anti-inflammatory drugs can reduce kidney function and raise "
                     "blood pressure. Review whether it is needed and whether an alternative is appropriate.",
    },
    {
        "code": "metformin",
        "substrings": ["metformin"],
        "title": "Metformin and kidney function",
        "rationale": "Metformin dosing and continuation depend on eGFR thresholds. Confirm the "
                     "current eGFR and dose with the prescriber.",
    },
    {
        "code": "acei_arb",
        "substrings": ["lisinopril", "enalapril", "ramipril", "perindopril", "captopril",
                       "fosinopril", "benazepril", "losartan", "valsartan", "irbesartan",
                       "candesartan", "olmesartan", "telmisartan", "eprosartan"],
        "title": "RAS inhibitor: monitor creatinine and potassium",
        "rationale": "ACE inhibitors and ARBs are commonly used in CKD; creatinine and potassium "
                     "should be checked after initiation or dose changes.",
    },
    {
        "code": "sglt2",
        "substrings": ["dapagliflozin", "empagliflozin", "canagliflozin", "ertugliflozin", "gliflozin"],
        "title": "SGLT2 inhibitor review",
        "rationale": "SGLT2 inhibitors are used in eligible CKD patients; confirm eligibility and "
                     "monitoring with the clinician.",
    },
    {
        "code": "potassium_sparing",
        "substrings": ["spironolactone", "eplerenone", "amiloride", "triamterene", "finerenone",
                       "potassium chloride", "kcl"],
        "title": "Hyperkalemia risk medication",
        "rationale": "This medication can raise potassium. Review alongside the latest potassium "
                     "result, especially as kidney function declines.",
    },
    {
        "code": "nephrotoxic",
        "substrings": ["lithium", "vancomycin", "gentamicin", "tobramycin", "amikacin",
                       "cisplatin", "cyclosporine", "tacrolimus"],
        "title": "Potentially nephrotoxic medication",
        "rationale": "This medication can affect the kidneys and may require monitoring of kidney "
                     "function and levels.",
    },
    {
        "code": "diuretic",
        "substrings": ["furosemide", "torsemide", "bumetanide", "hydrochlorothiazide",
                       "chlorthalidone", "indapamide"],
        "title": "Diuretic: monitor volume and electrolytes",
        "rationale": "Diuretics can affect volume status and electrolytes; review together with "
                     "weight, blood pressure, and laboratory trends.",
    },
]


def _check_med(med: dict[str, Any], egfr: Optional[float], potassium: Optional[float]) -> list[dict[str, Any]]:
    name = (med.get("name") or "").lower()
    flags: list[dict[str, Any]] = []
    for rule in RULES:
        if not any(sub in name for sub in rule["substrings"]):
            continue
        severity = "moderate"
        rationale = rule["rationale"]
        if rule["code"] == "nsaid":
            severity = "high" if (egfr is not None and egfr < 60) else "moderate"
        elif rule["code"] == "metformin":
            if egfr is not None and egfr < 30:
                severity = "critical"
                rationale = "Metformin is generally not recommended when eGFR is below 30. Prescriber review is needed."
            elif egfr is not None and egfr < 45:
                severity = "high"
                rationale = "Metformin requires dose review when eGFR is between 30 and 45. Prescriber review is needed."
            else:
                severity = "low"
        elif rule["code"] == "potassium_sparing":
            severity = "high" if (potassium is not None and potassium >= 5.5) else "moderate"
        elif rule["code"] == "nephrotoxic":
            severity = "high"
        flags.append(
            {
                "code": rule["code"],
                "title": rule["title"],
                "severity": severity,
                "rationale": rationale,
                "data": {"medication": med.get("name"), "dose": med.get("dose"), "eGFR": egfr},
            }
        )
    return flags


class MedicationSafetyAgent(Agent):
    name = "Medication Safety Agent"

    def run(self, ctx: CaseContext) -> AgentOutput:
        active = [m for m in ctx.medications if (m.get("status") or "active") == "active"]
        latest = ctx.labs_latest()
        egfr = latest.get("egfr", {}).get("value")
        potassium = latest.get("potassium", {}).get("value")

        flags: list[dict[str, Any]] = []
        for med in active:
            flags.extend(_check_med(med, egfr, potassium))

        severity = "info"
        order = {"info": 0, "low": 1, "moderate": 2, "high": 3, "critical": 4}
        for f in flags:
            if order[f["severity"]] > order[severity]:
                severity = f["severity"]

        if not active:
            fallback = "No active medications are documented; medication safety could not be reviewed."
            requires_review = False
        elif not flags:
            fallback = f"Reviewed {len(active)} active medication(s); no curated kidney-related concerns were detected. Clinical review is still required."
            requires_review = False
        else:
            lines = [f"{f['data'].get('medication')}: {f['title']} ({f['severity']})" for f in flags]
            fallback = (
                f"Reviewed {len(active)} active medication(s). {len(flags)} item(s) flagged for review:\n"
                + "\n".join(lines)
            )
            requires_review = True

        summary = (
            ctx.llm.write_summary(
                task="medication_safety",
                context={"active_medications": active, "flags": flags, "egfr": egfr, "potassium": potassium},
                fallback=fallback,
            )
            if ctx.llm
            else fallback
        )

        findings: list[AgentFinding] = [
            AgentFinding(
                agent=self.name,
                title="Medication safety review",
                summary=summary,
                severity=severity,
                requires_review=requires_review,
                data={"active_medications": active, "flags": flags, "egfr": egfr, "potassium": potassium},
            )
        ]
        if flags:
            findings.append(
                AgentFinding(
                    agent=self.name,
                    title="Medications flagged for pharmacist/clinician review",
                    summary="Flagged items should be reviewed by a qualified professional; no dose was changed.",
                    severity=severity,
                    requires_review=True,
                    data={"flags": flags},
                )
            )

        return AgentOutput(
            agent=self.name,
            summary=summary,
            findings=findings,
            requires_review=requires_review,
            data={"medication_flags": flags, "active_medications": active},
        )
