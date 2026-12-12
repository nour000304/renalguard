"""Medical Research Agent: retrieve cited evidence from the curated library."""
from __future__ import annotations

from typing import Any

from .base import Agent, AgentFinding, AgentOutput, CaseContext
from ..rag.retriever import get_retriever

KEYWORDS = {
    "egfr": ["egfr", "gfr", "staging"],
    "creatinine": ["creatinine", "egfr", "equation"],
    "uacr": ["uacr", "albuminuria", "a3"],
    "potassium": ["potassium", "hyperkalemia"],
    "bicarbonate": ["bicarbonate", "acidosis"],
    "hemoglobin": ["anemia"],
}


def _build_query(ctx: CaseContext) -> str:
    terms: list[str] = []
    latest = ctx.labs_latest()
    for analyte in latest:
        terms.extend(KEYWORDS.get(analyte, [analyte]))
    vitals = ctx.vitals_latest()
    if "systolic" in vitals or "diastolic" in vitals:
        terms += ["blood pressure", "hypertension"]
    meds = " ".join((m.get("name") or "").lower() for m in ctx.medications)
    if any(k in meds for k in ("pril", "sartan", "gliflozin", "metformin", "ibuprofen", "spironolactone")):
        terms += ["medication", "sglt2", "ras", "nsaid", "potassium"]
    if not terms:
        terms = ["ckd", "egfr", "uacr", "monitoring", "risk"]
    return " ".join(dict.fromkeys(terms))


class ResearchAgent(Agent):
    name = "Medical Research Agent"

    def run(self, ctx: CaseContext) -> AgentOutput:
        query = _build_query(ctx)
        results = get_retriever().search(query, top_k=4)
        lines = [f"[{r['id']}] {r['title']} ({r['source']}) - {r['url']}" for r in results]
        fallback = (
            "Relevant guideline passages:\n" + "\n".join(lines)
            if results
            else "No matching guideline passages were found for this case."
        )
        summary = (
            ctx.llm.write_summary(task="evidence_retrieval", context={"query": query, "results": results}, fallback=fallback)
            if ctx.llm
            else fallback
        )
        sources = [
            {"id": r["id"], "title": r["title"], "source": r["source"], "url": r["url"],
             "text": r["text"], "score": r.get("score")}
            for r in results
        ]
        finding = AgentFinding(
            agent=self.name,
            title="Guideline evidence",
            summary=summary,
            severity="info",
            requires_review=False,
            data={"query": query, "results": results},
            sources=sources,
        )
        return AgentOutput(agent=self.name, summary=summary, findings=[finding], requires_review=False,
                           data={"query": query, "evidence": sources})
