"""Lifestyle Support Agent: clinician-approved educational content only.

Provides general education from a curated set of topics. It never prescribes
restrictive diets, fluid limits, or any treatment change.
"""
from __future__ import annotations

from typing import Any

from .base import Agent, AgentFinding, AgentOutput, CaseContext

EDUCATION: list[dict[str, Any]] = [
    {
        "id": "understanding-egfr",
        "title": "Understanding eGFR and UACR",
        "tags": ["egfr", "uacr", "general"],
        "text": "eGFR estimates how well the kidneys filter, while UACR measures albumin in the urine. "
                "Trends over time matter more than a single reading. Your care team interprets these together.",
    },
    {
        "id": "home-bp",
        "title": "Measuring blood pressure at home",
        "tags": ["hypertension", "blood pressure", "home"],
        "text": "Sit quietly for five minutes, keep your arm supported at heart level, and take two readings. "
                "Record the numbers and the time so your care team can see the pattern.",
    },
    {
        "id": "diabetes-control",
        "title": "Blood sugar and kidney health",
        "tags": ["diabetes", "glucose", "general"],
        "text": "Keeping blood sugar in the range agreed with your care team helps protect the kidneys over time. "
                "Discuss any changes to your diabetes plan with your clinician.",
    },
    {
        "id": "medication-adherence",
        "title": "Keeping an accurate medication list",
        "tags": ["medication", "general"],
        "text": "Keep an up-to-date list of all medicines, including over-the-counter drugs and supplements, and share it "
                "at each visit. Some common medicines can affect the kidneys, so your care team should review them.",
    },
    {
        "id": "weight-tracking",
        "title": "Tracking your weight",
        "tags": ["weight", "fluid", "general"],
        "text": "Weighing yourself at the same time of day can help you and your care team notice meaningful changes. "
                "A change in weight is one piece of information and is not by itself a diagnosis.",
    },
    {
        "id": "when-to-seek-care",
        "title": "When to contact your care team",
        "tags": ["safety", "general"],
        "text": "Contact your care team if you feel unwell, notice a big change in your readings, or have concerns about "
                "your medicines. For emergencies, seek urgent medical care.",
    },
]


def _select(patient: dict[str, Any]) -> list[dict[str, Any]]:
    tags = {"general"}
    text = " ".join([*(patient.get("diagnoses") or []), *(patient.get("comorbidities") or [])]).lower()
    if "diabet" in text:
        tags.add("diabetes")
    if "hypertens" in text:
        tags.add("hypertension")
    chosen = [e for e in EDUCATION if tags & set(e["tags"])]
    return chosen[:3]


class LifestyleAgent(Agent):
    name = "Lifestyle Support Agent"

    def run(self, ctx: CaseContext) -> AgentOutput:
        items = _select(ctx.patient)
        lines = [f"- {e['title']}: {e['text']}" for e in items]
        fallback = (
            "Clinician-approved educational content (general information only, not a treatment plan):\n"
            + "\n".join(lines)
            if items
            else "No educational content selected."
        )
        summary = (
            ctx.llm.write_summary(task="lifestyle_education", context={"items": items}, fallback=fallback)
            if ctx.llm
            else fallback
        )
        finding = AgentFinding(
            agent=self.name,
            title="Patient education",
            summary=summary,
            severity="info",
            requires_review=False,
            data={"education": items},
            sources=[{"title": e["title"]} for e in items],
        )
        return AgentOutput(agent=self.name, summary=summary, findings=[finding], requires_review=False,
                           data={"education": items})
