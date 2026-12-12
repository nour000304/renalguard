"""Agent base types and shared case context."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any, Optional

from pydantic import BaseModel, Field

from ..clinical.calculations import ckd_epi_2021, creatinine_umol_to_mgdl
from ..llm.base import LLMProvider

SEVERITY_ORDER = {"info": 0, "low": 1, "moderate": 2, "high": 3, "critical": 4}


class AgentFinding(BaseModel):
    agent: str
    title: str
    summary: str
    severity: str = "info"
    requires_review: bool = False
    data: dict[str, Any] = Field(default_factory=dict)
    sources: list[dict[str, Any]] = Field(default_factory=list)


class AgentOutput(BaseModel):
    agent: str
    summary: str
    findings: list[AgentFinding] = Field(default_factory=list)
    requires_review: bool = False
    data: dict[str, Any] = Field(default_factory=dict)


def _to_dt(value: Any) -> Optional[dt.datetime]:
    if isinstance(value, dt.datetime):
        return value
    if isinstance(value, str):
        try:
            return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


def _is_umol(unit: str | None) -> bool:
    if not unit:
        return False
    u = unit.lower().replace("µ", "u")
    return "umol" in u


@dataclass
class CaseContext:
    patient: dict[str, Any]
    labs: list[dict[str, Any]] = field(default_factory=list)
    vitals: list[dict[str, Any]] = field(default_factory=list)
    medications: list[dict[str, Any]] = field(default_factory=list)
    report_text: Optional[str] = None
    report_id: Optional[int] = None
    extraction_meta: dict[str, Any] = field(default_factory=dict)
    prior: dict[str, AgentOutput] = field(default_factory=dict)
    llm: Optional[LLMProvider] = None

    # ----- derived views -----
    def _series_by_analyte(self) -> dict[str, list[dict[str, Any]]]:
        series: dict[str, list[dict[str, Any]]] = {}
        for lab in self.labs:
            if (lab.get("status") or "extracted") == "rejected":
                continue
            at = _to_dt(lab.get("collected_at"))
            if at is None:
                continue
            series.setdefault(lab["analyte"], []).append(
                {
                    "at": at,
                    "value": float(lab["value"]),
                    "unit": lab.get("unit"),
                    "ref_low": lab.get("ref_low"),
                    "ref_high": lab.get("ref_high"),
                    "confidence": lab.get("confidence"),
                    "report_id": lab.get("report_id"),
                    "page": lab.get("page"),
                }
            )
        for points in series.values():
            points.sort(key=lambda p: p["at"])
        return series

    def _computed_egfr_series(self) -> list[dict[str, Any]]:
        age = self.patient.get("age")
        sex = self.patient.get("sex")
        if age is None or sex not in ("male", "female"):
            return []
        out: list[dict[str, Any]] = []
        for point in self._series_by_analyte().get("creatinine", []):
            scr = point["value"]
            if _is_umol(point.get("unit")):
                scr = creatinine_umol_to_mgdl(scr)
            egfr = ckd_epi_2021(scr, age, sex)
            if egfr is not None:
                out.append({"at": point["at"], "value": egfr, "unit": "mL/min/1.73m2", "computed": True})
        return out

    def trends(self) -> dict[str, list[dict[str, Any]]]:
        series = self._series_by_analyte()
        if not series.get("egfr"):
            computed = self._computed_egfr_series()
            if computed:
                series["egfr"] = computed
        return series

    def labs_latest(self) -> dict[str, dict[str, Any]]:
        latest: dict[str, dict[str, Any]] = {}
        for analyte, points in self.trends().items():
            latest[analyte] = points[-1]
        return latest

    def vitals_series(self) -> dict[str, list[dict[str, Any]]]:
        series: dict[str, list[dict[str, Any]]] = {}
        for v in self.vitals:
            at = _to_dt(v.get("measured_at"))
            if at is None:
                continue
            series.setdefault(v["kind"], []).append(
                {"at": at, "value": float(v["value"]), "unit": v.get("unit"), "source": v.get("source")}
            )
        for points in series.values():
            points.sort(key=lambda p: p["at"])
        return series

    def vitals_latest(self) -> dict[str, dict[str, Any]]:
        return {kind: points[-1] for kind, points in self.vitals_series().items() if points}


class Agent:
    name = "Base Agent"

    def run(self, ctx: CaseContext) -> AgentOutput:  # pragma: no cover - interface
        raise NotImplementedError
