"""Transparent clinical safety rules.

These rules flag items that may need professional review. They never diagnose,
prescribe, or change treatment. Every flag records a rationale so a clinician
can see exactly why the system surfaced it.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Any, Optional

from .calculations import (
    bp_category,
    classify_vs_range,
    egfr_stage,
    percent_change,
    uacr_category,
)

SEVERITY_ORDER = {"info": 0, "low": 1, "moderate": 2, "high": 3, "critical": 4}


@dataclass
class RuleFlag:
    code: str
    title: str
    severity: str
    rationale: str
    requires_review: bool = True
    data: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "title": self.title,
            "severity": self.severity,
            "rationale": self.rationale,
            "requires_review": self.requires_review,
            "data": self.data,
        }


def _as_dt(value: Any) -> Optional[dt.datetime]:
    if isinstance(value, dt.datetime):
        return value
    if isinstance(value, str):
        try:
            return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


def _series(trends: dict[str, list[dict]], analyte: str) -> list[dict]:
    return trends.get(analyte, []) or []


def evaluate(
    patient: dict[str, Any],
    labs_latest: dict[str, dict[str, Any]],
    trends: dict[str, list[dict[str, Any]]],
    vitals_latest: dict[str, dict[str, Any]],
    vitals_series: dict[str, list[dict[str, Any]]],
    medication_flags: list[dict[str, Any]],
    extraction_meta: dict[str, Any],
) -> dict[str, Any]:
    flags: list[RuleFlag] = []

    def add(flag: RuleFlag) -> None:
        flags.append(flag)

    egfr = labs_latest.get("egfr", {}).get("value")
    creat = labs_latest.get("creatinine")
    uacr = labs_latest.get("uacr")
    potassium = labs_latest.get("potassium")
    bicarbonate = labs_latest.get("bicarbonate")
    hemoglobin = labs_latest.get("hemoglobin")

    # ---- Data completeness / extraction quality ----
    if patient.get("age") is None or patient.get("sex") not in ("male", "female"):
        if creat:
            add(RuleFlag(
                code="missing_demographics",
                title="Cannot compute eGFR without age and sex",
                severity="moderate",
                rationale="The CKD-EPI 2021 equation needs age and biological sex. Provide them before kidney function can be estimated.",
                data={"age": patient.get("age"), "sex": patient.get("sex")},
            ))
    if not creat and egfr is None:
        add(RuleFlag(
            code="missing_kidney_function",
            title="No creatinine or eGFR available",
            severity="moderate",
            rationale="Kidney filtration cannot be assessed without a serum creatinine or a reported eGFR.",
        ))
    if not uacr:
        add(RuleFlag(
            code="missing_albuminuria",
            title="Albuminuria (UACR) not available",
            severity="info",
            rationale="KDIGO staging combines eGFR and albuminuria. Without UACR the risk classification is incomplete.",
            requires_review=False,
        ))

    low_conf = extraction_meta.get("low_confidence_fields") or []
    if low_conf:
        add(RuleFlag(
            code="low_confidence_extraction",
            title="Low-confidence field(s) need confirmation",
            severity="moderate",
            rationale="One or more extracted values had low confidence. A human should confirm them against the source report before use.",
            data={"fields": low_conf},
        ))
    if extraction_meta.get("missing_units"):
        add(RuleFlag(
            code="missing_units",
            title="Missing or unclear units",
            severity="moderate",
            rationale="Values without a recognized unit cannot be interpreted safely.",
            data={"fields": extraction_meta["missing_units"]},
        ))

    # ---- eGFR / G stage ----
    if egfr is not None:
        stage = egfr_stage(egfr)
        if egfr < 15:
            add(RuleFlag("egfr_failure", "eGFR in kidney-failure range",
                         "critical", f"eGFR {egfr} mL/min/1.73m^2 is below 15 (G5). Prompt nephrology review is appropriate.",
                         data={"egfr": egfr, "stage": stage}))
        elif egfr < 30:
            add(RuleFlag("egfr_g4", "eGFR severely decreased (G4)",
                         "high", f"eGFR {egfr} mL/min/1.73m^2 is between 15 and 29.",
                         data={"egfr": egfr, "stage": stage}))
        elif egfr < 45:
            add(RuleFlag("egfr_g3b", "eGFR moderately to severely decreased (G3b)",
                         "moderate", f"eGFR {egfr} mL/min/1.73m^2 is between 30 and 44.",
                         data={"egfr": egfr, "stage": stage}))

        series = _series(trends, "egfr")
        if len(series) >= 2:
            first, last = series[0], series[-1]
            t0, t1 = _as_dt(first["at"]), _as_dt(last["at"])
            days = (t1 - t0).days if t0 and t1 else None
            drop = first["value"] - last["value"]
            pct = percent_change(first["value"], last["value"])
            rapid = (drop >= 5) or (pct is not None and pct <= -25)
            if rapid and (days is None or days <= 400):
                add(RuleFlag(
                    "egfr_rapid_decline",
                    "Rapid eGFR decline between measurements",
                    "high",
                    f"eGFR fell from {first['value']} to {last['value']} mL/min/1.73m^2"
                    + (f" over ~{days} days" if days is not None else "")
                    + ". Rapid decline warrants clinician review of cause and tempo.",
                    data={"first": first, "last": last, "days": days, "pct_change": pct},
                ))

    # ---- Albuminuria ----
    if uacr:
        cat = uacr_category(uacr["value"])
        if cat and cat["code"] == "A3":
            add(RuleFlag("uacr_a3", "Severely increased albuminuria (A3)",
                         "high", f"UACR {uacr['value']} mg/g is above 300.",
                         data={"uacr": uacr["value"], "category": cat}))
        elif cat and cat["code"] == "A2":
            add(RuleFlag("uacr_a2", "Moderately increased albuminuria (A2)",
                         "moderate", f"UACR {uacr['value']} mg/g is between 30 and 300.",
                         data={"uacr": uacr["value"], "category": cat}))

    # ---- Blood pressure ----
    sys_v = vitals_latest.get("systolic", {}).get("value")
    dia_v = vitals_latest.get("diastolic", {}).get("value")
    bpcat = bp_category(sys_v, dia_v)
    if bpcat == "hypertensive_crisis":
        add(RuleFlag("bp_crisis", "Blood pressure in crisis range",
                     "critical", f"Reading {sys_v}/{dia_v} mmHg is above 180/120. Urgent clinical assessment is advised.",
                     data={"systolic": sys_v, "diastolic": dia_v}))
    elif bpcat == "stage_2":
        add(RuleFlag("bp_stage2", "Blood pressure stage 2",
                     "high", f"Reading {sys_v}/{dia_v} mmHg is in stage 2 range (>=140/90).",
                     data={"systolic": sys_v, "diastolic": dia_v}))
    elif bpcat == "stage_1":
        add(RuleFlag("bp_stage1", "Blood pressure stage 1",
                     "low", f"Reading {sys_v}/{dia_v} mmHg is in stage 1 range (>=130/80).",
                     data={"systolic": sys_v, "diastolic": dia_v}))

    # ---- Other labs ----
    if potassium:
        if potassium["value"] >= 6.0:
            add(RuleFlag("hyperkalemia_critical", "Potassium critically high",
                         "critical", f"Potassium {potassium['value']} mmol/L is at/above 6.0.",
                         data={"potassium": potassium["value"]}))
        elif potassium["value"] >= 5.5:
            add(RuleFlag("hyperkalemia", "Potassium elevated",
                         "high", f"Potassium {potassium['value']} mmol/L is at/above 5.5.",
                         data={"potassium": potassium["value"]}))
    if bicarbonate and bicarbonate["value"] < 22:
        sev = "moderate" if bicarbonate["value"] < 18 else "low"
        add(RuleFlag("metabolic_acidosis", "Low bicarbonate (metabolic acidosis context)",
                     sev, f"Bicarbonate {bicarbonate['value']} mmol/L is below 22.",
                     data={"bicarbonate": bicarbonate["value"]}))
    if hemoglobin and hemoglobin["value"] < 10:
        add(RuleFlag("anemia", "Low hemoglobin",
                     "moderate", f"Hemoglobin {hemoglobin['value']} g/dL is below 10; anemia is common in CKD and should be reviewed.",
                     data={"hemoglobin": hemoglobin["value"]}))

    # ---- Weight / fluid context ----
    weight_series = vitals_series.get("weight_kg", [])
    if len(weight_series) >= 2:
        prev, last = weight_series[-2], weight_series[-1]
        delta = last["value"] - prev["value"]
        pct = percent_change(prev["value"], last["value"])
        if delta >= 2.0 or (pct is not None and pct >= 3.0):
            add(RuleFlag("weight_gain", "Weight increase since previous reading",
                         "low", f"Weight changed by {delta:+.1f} kg ({pct:+.1f}%). This is monitoring context only and is not diagnostic of fluid overload.",
                         data={"previous": prev["value"], "latest": last["value"], "delta": delta},
                         ))

    # ---- Medication review flags from Medication Safety Agent ----
    for mf in medication_flags:
        add(RuleFlag(
            code=mf.get("code", "medication_review"),
            title=mf.get("title", "Medication review"),
            severity=mf.get("severity", "moderate"),
            rationale=mf.get("rationale", "Medication item flagged for pharmacist/clinician review."),
            data=mf.get("data", {}),
        ))

    # ---- Chronicity reminder ----
    add(RuleFlag(
        code="ckd_chronicity",
        title="CKD requires persistence over time",
        severity="info",
        rationale="A single abnormal result does not define CKD. The condition is generally based on abnormalities present for at least three months.",
        requires_review=False,
    ))

    highest = max((f.severity for f in flags), key=lambda s: SEVERITY_ORDER[s], default="info")
    requires_human = any(f.requires_review for f in flags)
    return {
        "flags": [f.as_dict() for f in flags],
        "highest_severity": highest,
        "requires_human_review": requires_human,
        "flag_count": len(flags),
    }
