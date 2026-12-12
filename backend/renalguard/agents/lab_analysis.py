"""Lab Analysis Agent: parse laboratory report text into structured values.

Deterministic regex extraction with explicit unit handling, reference ranges,
source snippets, and a per-value confidence score. Uncertain fields are surfaced
for human confirmation rather than guessed.
"""
from __future__ import annotations

import datetime as dt
import re
from typing import Any, Optional

from .base import Agent, AgentFinding, AgentOutput, CaseContext
from ..clinical.calculations import creatinine_umol_to_mgdl

# Order matters: more specific patterns first (e.g. UACR before creatinine).
ANALYTES: list[dict[str, Any]] = [
    {
        "key": "uacr",
        "display": "Urine albumin-to-creatinine ratio (UACR)",
        "unit": "mg/g",
        "patterns": [r"\buacr\b", r"albumin\s*[/\-\s]*(?:to\s*)?creatinine", r"\bmicroalbumin\b"],
        "unit_pat": r"mg\s*/\s*g",
    },
    {
        "key": "egfr",
        "display": "Estimated GFR (eGFR)",
        "unit": "mL/min/1.73m2",
        "patterns": [r"\begfr\b", r"estimated\s+gfr", r"\bgfr\b"],
        "unit_pat": r"ml\s*/\s*min(?:/1\.73\s*m2)?",
    },
    {
        "key": "creatinine",
        "display": "Serum creatinine",
        "unit": "mg/dL",
        "patterns": [r"\bcreatinine\b(?!\s*ratio)", r"\bscr\b"],
        "unit_pat": r"(?:mg\s*/\s*dl|umol\s*/\s*l|µmol\s*/\s*l)",
    },
    {
        "key": "potassium",
        "display": "Potassium",
        "unit": "mmol/L",
        "patterns": [r"\bpotassium\b", r"\bk\++\b"],
        "unit_pat": r"mmol\s*/\s*l",
    },
    {
        "key": "bicarbonate",
        "display": "Bicarbonate",
        "unit": "mmol/L",
        "patterns": [r"\bbicarbonate\b", r"\bco2\b", r"\bhco3\b"],
        "unit_pat": r"mmol\s*/\s*l",
    },
    {
        "key": "hemoglobin",
        "display": "Hemoglobin",
        "unit": "g/dL",
        "patterns": [r"\bhemoglobin\b", r"\bhaemoglobin\b", r"\bhgb\b", r"\bhb\b"],
        "unit_pat": r"(?:g\s*/\s*dl|g\s*/\s*l)",
    },
    {
        "key": "sodium",
        "display": "Sodium",
        "unit": "mmol/L",
        "patterns": [r"\bsodium\b", r"\bna\+*\b"],
        "unit_pat": r"mmol\s*/\s*l",
    },
    {
        "key": "bun",
        "display": "Blood urea nitrogen",
        "unit": "mg/dL",
        "patterns": [r"\bbun\b", r"blood\s+urea\s+nitrogen", r"\burea\b"],
        "unit_pat": r"mg\s*/\s*dl",
    },
    {
        "key": "glucose",
        "display": "Glucose",
        "unit": "mg/dL",
        "patterns": [r"\bglucose\b"],
        "unit_pat": r"mg\s*/\s*dl",
    },
    {
        "key": "hba1c",
        "display": "Hemoglobin A1c",
        "unit": "%",
        "patterns": [r"\bhba1c\b", r"\ba1c\b", r"glycated\s+hemoglobin"],
        "unit_pat": r"%",
    },
]
_ANALYTE_BY_KEY = {a["key"]: a for a in ANALYTES}

NUM_RE = re.compile(r"\d+(?:\.\d+)?")
RANGE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(?:-|–|—|to)\s*(\d+(?:\.\d+)?)")
DATE_RES = [
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),
    re.compile(r"\b\d{4}/\d{1,2}/\d{1,2}\b"),
    re.compile(r"\b\d{1,2}/\d{1,2}/\d{2,4}\b"),
    re.compile(r"\b\d{1,2}\s+(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{4}\b", re.I),
    re.compile(r"\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+\d{1,2},?\s+\d{4}\b", re.I),
]


def find_report_date(text: str) -> Optional[dt.datetime]:
    for rx in DATE_RES:
        m = rx.search(text)
        if m:
            raw = m.group(0)
            for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%m/%d/%Y", "%m/%d/%y",
                        "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y", "%b %d %Y", "%B %d %Y"):
                try:
                    return dt.datetime.strptime(raw, fmt)
                except ValueError:
                    continue
    return None


def _strip_dates(line: str) -> str:
    out = line
    for rx in DATE_RES:
        out = rx.sub(" ", out)
    return out


def _detect_analyte(line_lower: str) -> Optional[dict[str, Any]]:
    for cfg in ANALYTES:
        for pat in cfg["patterns"]:
            if re.search(pat, line_lower):
                return cfg
    return None


def _detect_unit(line_lower: str, cfg: dict[str, Any]) -> Optional[str]:
    if re.search(cfg["unit_pat"], line_lower):
        return cfg["unit"]
    return None


def _convert_value(analyte: str, value: float, line_lower: str) -> float:
    if analyte == "creatinine" and ("umol" in line_lower.replace("µ", "u")):
        return round(creatinine_umol_to_mgdl(value), 3)
    if analyte == "hemoglobin" and re.search(r"g\s*/\s*l\b", line_lower) and not re.search(r"g\s*/\s*dl", line_lower):
        return round(value / 10.0, 2)
    return value


def parse_lab_text(text: str, report_date: Optional[dt.datetime] = None) -> dict[str, Any]:
    """Parse free text into structured lab values with confidence and provenance."""
    text = text or ""
    report_date = report_date or find_report_date(text) or dt.datetime.now()
    has_date = any(rx.search(text) for rx in DATE_RES)

    seen: dict[str, int] = {}
    labs: list[dict[str, Any]] = []
    low_confidence: list[dict[str, Any]] = []
    missing_units: list[dict[str, Any]] = []

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        line_lower = line.lower()
        cfg = _detect_analyte(line_lower)
        if not cfg:
            continue

        cleaned = _strip_dates(line)
        range_match = RANGE_RE.search(cleaned)
        ref_low = ref_high = None
        if range_match:
            ref_low = float(range_match.group(1))
            ref_high = float(range_match.group(2))
            cleaned = cleaned[: range_match.start()] + " " + cleaned[range_match.end():]

        numbers = NUM_RE.findall(cleaned)
        if not numbers:
            continue
        try:
            value = float(numbers[0])
        except ValueError:
            continue

        unit = _detect_unit(line_lower, cfg)
        value = _convert_value(cfg["key"], value, line_lower)
        if cfg["key"] == "creatinine" and "umol" in line_lower.replace("µ", "u"):
            if ref_low is not None:
                ref_low = round(creatinine_umol_to_mgdl(ref_low), 3)
            if ref_high is not None:
                ref_high = round(creatinine_umol_to_mgdl(ref_high), 3)

        confidence = 0.55
        if unit:
            confidence += 0.20
        if range_match:
            confidence += 0.15
        if has_date:
            confidence += 0.08
        confidence = round(min(confidence, 0.98), 2)

        seen[cfg["key"]] = seen.get(cfg["key"], 0) + 1
        entry = {
            "analyte": cfg["key"],
            "display_name": cfg["display"],
            "value": value,
            "unit": unit or cfg["unit"],
            "ref_low": ref_low,
            "ref_high": ref_high,
            "collected_at": report_date,
            "page": 1,
            "confidence": confidence,
            "raw_text": line,
            "has_unit": bool(unit),
        }
        labs.append(entry)
        if confidence < 0.6:
            low_confidence.append({"analyte": cfg["key"], "value": value, "page": 1, "confidence": confidence})
        if not unit:
            missing_units.append({"analyte": cfg["key"], "value": value})

    meta = {
        "report_date": report_date.isoformat(),
        "analyte_count": len(labs),
        "unique_analytes": sorted(seen.keys()),
        "low_confidence_fields": low_confidence,
        "missing_units": missing_units,
        "source_chars": len(text),
    }
    return {"labs": labs, "meta": meta}


class LabAnalysisAgent(Agent):
    name = "Lab Analysis Agent"

    def run(self, ctx: CaseContext) -> AgentOutput:
        recent = [l for l in ctx.labs if ctx.report_id and l.get("report_id") == ctx.report_id]
        scoped = recent or ctx.labs
        meta = ctx.extraction_meta or {}
        low_conf = meta.get("low_confidence_fields") or []
        missing_units = meta.get("missing_units") or []

        by_analyte: dict[str, dict[str, Any]] = {}
        for lab in scoped:
            by_analyte[lab["analyte"]] = lab

        lines = []
        for key, lab in sorted(by_analyte.items()):
            ref = ""
            if lab.get("ref_low") is not None or lab.get("ref_high") is not None:
                ref = f" (ref {lab.get('ref_low')}-{lab.get('ref_high')})"
            lines.append(
                f"{lab['display_name']}: {lab['value']} {lab['unit']}{ref} [confidence {lab.get('confidence', 0.5)}]"
            )

        worst = "info"
        requires_review = bool(low_conf or missing_units)
        if low_conf:
            worst = "moderate"
        if missing_units:
            worst = "moderate"

        if requires_review:
            header = (
                f"Extracted {len(scoped)} value(s) but {len(low_conf)} low-confidence field(s) "
                f"and {len(missing_units)} missing-unit field(s) need confirmation."
            )
        elif scoped:
            header = f"Extracted {len(scoped)} laboratory value(s) with adequate confidence."
        else:
            header = "No laboratory values are available yet."

        fallback = header + ("\n" + "\n".join(lines) if lines else "")
        summary = (ctx.llm.write_summary(task="lab_extraction", context={"labs": lines, "meta": meta}, fallback=fallback)
                   if ctx.llm else fallback)

        findings: list[AgentFinding] = []
        if scoped:
            findings.append(
                AgentFinding(
                    agent=self.name,
                    title="Laboratory extraction summary",
                    summary=summary,
                    severity=worst,
                    requires_review=requires_review,
                    data={"values": list(by_analyte.values()), "meta": meta},
                )
            )
        if low_conf or missing_units:
            findings.append(
                AgentFinding(
                    agent=self.name,
                    title="Fields requiring confirmation",
                    summary="Confirm the flagged values against the source report before they are used in calculations.",
                    severity="moderate",
                    requires_review=True,
                    data={"low_confidence": low_conf, "missing_units": missing_units},
                )
            )

        return AgentOutput(
            agent=self.name,
            summary=summary,
            findings=findings,
            requires_review=requires_review,
            data={"analyte_count": len(scoped), "meta": meta},
        )
