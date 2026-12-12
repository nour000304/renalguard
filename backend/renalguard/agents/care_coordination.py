"""Care Coordination Agent.

Turns approved findings into a clinician review task and a draft notification.
Nothing is sent automatically: actions are created in a pending/draft state and
require explicit clinician approval.
"""
from __future__ import annotations

from typing import Any

from .base import Agent, AgentFinding, AgentOutput, CaseContext
from ..config import get_settings

SEVERITY_ORDER = {"info": 0, "low": 1, "moderate": 2, "high": 3, "critical": 4}
PRIORITY_BY_SEVERITY = {
    "critical": "urgent",
    "high": "high",
    "moderate": "normal",
    "low": "low",
    "info": "low",
}


class CareCoordinationAgent(Agent):
    name = "Care Coordination Agent"

    def run(self, ctx: CaseContext) -> AgentOutput:
        settings = get_settings()
        safety = ctx.prior.get("Clinical Safety Agent")
        severity = (safety.data.get("highest_severity") if safety else "info") or "info"
        priority = PRIORITY_BY_SEVERITY.get(severity, "normal")

        notable: list[str] = []
        if safety:
            for flag in safety.data.get("flags", []):
                if SEVERITY_ORDER.get(flag["severity"], 0) >= SEVERITY_ORDER["moderate"]:
                    notable.append(f"{flag['title']} ({flag['severity']})")

        patient_name = ctx.patient.get("name", "the patient")
        title = f"Review RenalGuard findings for {patient_name}"
        description_parts = []
        if notable:
            description_parts.append("Items to review:\n" + "\n".join(f"- {n}" for n in notable))
        else:
            description_parts.append("Routine review of the latest RenalGuard analysis.")
        description = "\n".join(description_parts)

        summary_sections = []
        for key in ("Lab Analysis Agent", "Progression Agent", "Medication Safety Agent",
                    "Medical Research Agent", "Clinical Safety Agent"):
            out = ctx.prior.get(key)
            if out:
                summary_sections.append(f"{out.agent}: {out.summary}")
        clinician_summary = "\n\n".join(summary_sections) or "No agent findings available."

        requires_approval = settings.require_clinician_approval
        task = {
            "title": title,
            "description": description,
            "priority": priority,
            "requires_approval": requires_approval,
        }
        notification = {
            "channel": "in_app",
            "subject": "RenalGuard review task created",
            "body": (
                f"A {priority}-priority review task was prepared for {patient_name}. "
                "Sending to the patient is pending clinician approval."
            ),
        }

        fallback = (
            f"Prepared {'an' if priority[0] in 'aeiou' else 'a'} {priority}-priority clinician review task "
            f"with {len(notable)} item(s) to review. "
            "A patient reminder was drafted and will be sent only after clinician approval."
        )
        summary = (
            ctx.llm.write_summary(
                task="care_coordination",
                context={"task": task, "notification": notification, "summary": clinician_summary},
                fallback=fallback,
            )
            if ctx.llm
            else fallback
        )

        findings = [
            AgentFinding(
                agent=self.name,
                title="Clinician review task drafted",
                summary=description,
                severity=severity,
                requires_review=requires_approval,
                data={"task": task},
            ),
            AgentFinding(
                agent=self.name,
                title="Patient notification drafted (pending approval)",
                summary=notification["body"],
                severity="info",
                requires_review=requires_approval,
                data={"notification": notification},
            ),
        ]

        return AgentOutput(
            agent=self.name,
            summary=summary,
            findings=findings,
            requires_review=True,
            data={
                "task": task,
                "notification": notification,
                "clinician_summary": clinician_summary,
                "priority": priority,
            },
        )
