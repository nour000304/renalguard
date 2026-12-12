"""Progression Agent: compare measurements over time and summarize trends."""
from __future__ import annotations

from typing import Any

from .base import Agent, AgentFinding, AgentOutput, CaseContext
from ..clinical.calculations import percent_change, trend_direction

TREND_ANALYTES = ["egfr", "creatinine", "uacr", "potassium", "hemoglobin"]
LABELS = {
    "egfr": "eGFR",
    "creatinine": "Serum creatinine",
    "uacr": "UACR",
    "potassium": "Potassium",
    "hemoglobin": "Hemoglobin",
}


class ProgressionAgent(Agent):
    name = "Progression Agent"

    def run(self, ctx: CaseContext) -> AgentOutput:
        trends = ctx.trends()
        summary_rows: list[dict[str, Any]] = []
        lines: list[str] = []
        concerning = False

        for analyte in TREND_ANALYTES:
            series = trends.get(analyte, [])
            if len(series) < 2:
                continue
            first, last = series[0], series[-1]
            days = (last["at"] - first["at"]).days
            delta = round(last["value"] - first["value"], 3)
            pct = percent_change(first["value"], last["value"])
            direction = trend_direction([p["value"] for p in series])
            row = {
                "analyte": analyte,
                "label": LABELS.get(analyte, analyte),
                "first": {"at": first["at"].isoformat(), "value": first["value"]},
                "last": {"at": last["at"].isoformat(), "value": last["value"]},
                "unit": last.get("unit"),
                "delta": delta,
                "pct_change": pct,
                "days": days,
                "direction": direction,
                "points": len(series),
            }
            summary_rows.append(row)
            lines.append(
                f"{row['label']}: {first['value']} -> {last['value']} {row['unit'] or ''} "
                f"({pct:+.1f}%) over {days} days ({direction})."
            )

            if analyte == "egfr" and (delta <= -5 or (pct is not None and pct <= -15)):
                concerning = True
            if analyte == "creatinine" and (pct is not None and pct >= 15):
                concerning = True
            if analyte == "uacr" and direction == "increasing" and (pct is not None and pct >= 30):
                concerning = True

        vitals = ctx.vitals_series()
        vital_rows: list[dict[str, Any]] = []
        for kind in ("systolic", "diastolic", "weight_kg"):
            series = vitals.get(kind, [])
            if len(series) >= 2:
                first, last = series[0], series[-1]
                vital_rows.append(
                    {
                        "kind": kind,
                        "first": {"at": first["at"].isoformat(), "value": first["value"]},
                        "last": {"at": last["at"].isoformat(), "value": last["value"]},
                        "delta": round(last["value"] - first["value"], 2),
                        "pct_change": percent_change(first["value"], last["value"]),
                        "unit": last.get("unit"),
                        "points": len(series),
                    }
                )

        if not summary_rows:
            fallback = "Insufficient historical laboratory data to compare trends (need at least two time points)."
        else:
            fallback = "Longitudinal comparison:\n" + "\n".join(lines)
            if concerning:
                fallback += "\nOne or more trends may warrant clinician review."

        summary = (
            ctx.llm.write_summary(
                task="progression_trends",
                context={"lab_trends": summary_rows, "vital_trends": vital_rows},
                fallback=fallback,
            )
            if ctx.llm
            else fallback
        )

        findings: list[AgentFinding] = [
            AgentFinding(
                agent=self.name,
                title="Longitudinal comparison",
                summary=summary,
                severity="moderate" if concerning else "info",
                requires_review=concerning,
                data={"lab_trends": summary_rows, "vital_trends": vital_rows},
            )
        ]
        if concerning:
            findings.append(
                AgentFinding(
                    agent=self.name,
                    title="Trend that may warrant review",
                    summary="A kidney-related measurement changed materially between time points.",
                    severity="moderate",
                    requires_review=True,
                    data={"trends": summary_rows},
                )
            )

        return AgentOutput(
            agent=self.name,
            summary=summary,
            findings=findings,
            requires_review=concerning,
            data={"lab_trends": summary_rows, "vital_trends": vital_rows},
        )
