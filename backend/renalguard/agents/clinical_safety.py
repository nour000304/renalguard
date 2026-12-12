"""Clinical Safety Agent: transparent rule engine and escalation decision."""
from __future__ import annotations

from typing import Any

from .base import Agent, AgentFinding, AgentOutput, CaseContext
from ..clinical.rules import evaluate

SEVERITY_ORDER = {"info": 0, "low": 1, "moderate": 2, "high": 3, "critical": 4}


class ClinicalSafetyAgent(Agent):
    name = "Clinical Safety Agent"

    def run(self, ctx: CaseContext) -> AgentOutput:
        med_flags: list[dict[str, Any]] = []
        med_out = ctx.prior.get("Medication Safety Agent")
        if med_out:
            med_flags = med_out.data.get("medication_flags", [])

        result = evaluate(
            patient=ctx.patient,
            labs_latest=ctx.labs_latest(),
            trends=ctx.trends(),
            vitals_latest=ctx.vitals_latest(),
            vitals_series=ctx.vitals_series(),
            medication_flags=med_flags,
            extraction_meta=ctx.extraction_meta or {},
        )
        flags = result["flags"]
        highest = result["highest_severity"]
        requires_human = result["requires_human_review"]

        notable = [f for f in flags if SEVERITY_ORDER[f["severity"]] >= SEVERITY_ORDER["high"]]
        if notable:
            head = f"Safety review found {len(notable)} high-or-critical flag(s); highest severity: {highest}."
        else:
            head = f"Safety review complete; highest severity: {highest}."
        head += " Human review is " + ("required." if requires_human else "not required, but recommended.")

        fallback = head + ("\nKey items:\n" + "\n".join(f"- {f['title']} ({f['severity']})" for f in notable) if notable else "")
        summary = (
            ctx.llm.write_summary(
                task="clinical_safety",
                context={"flags": flags, "highest_severity": highest, "requires_human_review": requires_human},
                fallback=fallback,
            )
            if ctx.llm
            else fallback
        )

        findings: list[AgentFinding] = []
        for flag in flags:
            findings.append(
                AgentFinding(
                    agent=self.name,
                    title=flag["title"],
                    summary=flag["rationale"],
                    severity=flag["severity"],
                    requires_review=flag["requires_review"],
                    data={"code": flag["code"], **flag.get("data", {})},
                )
            )
        findings.append(
            AgentFinding(
                agent=self.name,
                title="Escalation decision",
                summary=head,
                severity=highest,
                requires_review=requires_human,
                data={
                    "requires_human_review": requires_human,
                    "highest_severity": highest,
                    "flag_count": result["flag_count"],
                },
            )
        )

        return AgentOutput(
            agent=self.name,
            summary=summary,
            findings=findings,
            requires_review=requires_human,
            data=result,
        )
