"""Deterministic clinical calculations used by the agents.

References:
- CKD-EPI 2021 creatinine equation (race-free), NKF/ASN.
- KDIGO 2024 CKD guideline: GFR (G) and albuminuria (A) categories + risk.
- ACC/AHA blood pressure categories (for context only).
"""
from __future__ import annotations

import math
from typing import Optional

CREATININE_UMOL_PER_MGDL = 88.4

G_STAGES = [
    ("G1", 90, math.inf, "Normal or high"),
    ("G2", 60, 90, "Mildly decreased"),
    ("G3a", 45, 60, "Mildly to moderately decreased"),
    ("G3b", 30, 45, "Moderately to severely decreased"),
    ("G4", 15, 30, "Severely decreased"),
    ("G5", 0, 15, "Kidney failure"),
]


def creatinine_umol_to_mgdl(value: float) -> float:
    return value / CREATININE_UMOL_PER_MGDL


def ckd_epi_2021(scr_mg_dl: float, age: int, sex: str) -> Optional[float]:
    """Estimate GFR (mL/min/1.73m^2) with the CKD-EPI 2021 creatinine equation."""
    if scr_mg_dl is None or scr_mg_dl <= 0 or age is None or age <= 0:
        return None
    if sex not in ("male", "female"):
        return None
    female = sex == "female"
    kappa = 0.7 if female else 0.9
    alpha = -0.241 if female else -0.302
    ratio = scr_mg_dl / kappa
    egfr = (
        142
        * (min(ratio, 1.0) ** alpha)
        * (max(ratio, 1.0) ** -1.200)
        * (0.9938 ** age)
        * (1.012 if female else 1.0)
    )
    return round(egfr, 1)


def egfr_stage(egfr: Optional[float]) -> Optional[dict]:
    if egfr is None:
        return None
    for code, low, high, label in G_STAGES:
        if low <= egfr < high:
            return {"code": code, "label": label, "low": low, "high": None if math.isinf(high) else high}
    return None


def uacr_category(uacr_mg_g: Optional[float]) -> Optional[dict]:
    if uacr_mg_g is None:
        return None
    if uacr_mg_g < 30:
        return {"code": "A1", "label": "Normal to mildly increased"}
    if uacr_mg_g <= 300:
        return {"code": "A2", "label": "Moderately increased"}
    return {"code": "A3", "label": "Severely increased"}


_KDIGO_RISK = {
    ("G1", "A1"): "low",
    ("G1", "A2"): "moderate",
    ("G1", "A3"): "high",
    ("G2", "A1"): "low",
    ("G2", "A2"): "moderate",
    ("G2", "A3"): "high",
    ("G3a", "A1"): "moderate",
    ("G3a", "A2"): "high",
    ("G3a", "A3"): "very_high",
    ("G3b", "A1"): "high",
    ("G3b", "A2"): "very_high",
    ("G3b", "A3"): "very_high",
    ("G4", "A1"): "very_high",
    ("G4", "A2"): "very_high",
    ("G4", "A3"): "very_high",
    ("G5", "A1"): "very_high",
    ("G5", "A2"): "very_high",
    ("G5", "A3"): "very_high",
}


def kdigo_risk(g_code: Optional[str], a_code: Optional[str]) -> Optional[str]:
    if not g_code or not a_code:
        return None
    return _KDIGO_RISK.get((g_code, a_code))


def bp_category(systolic: Optional[float], diastolic: Optional[float]) -> Optional[str]:
    if systolic is None or diastolic is None:
        return None
    if systolic > 180 or diastolic > 120:
        return "hypertensive_crisis"
    if systolic >= 140 or diastolic >= 90:
        return "stage_2"
    if systolic >= 130 or diastolic >= 80:
        return "stage_1"
    if 120 <= systolic <= 129 and diastolic < 80:
        return "elevated"
    if systolic < 120 and diastolic < 80:
        return "normal"
    return "unknown"


def percent_change(old: Optional[float], new: Optional[float]) -> Optional[float]:
    if old is None or new is None or old == 0:
        return None
    return round((new - old) / abs(old) * 100.0, 1)


def classify_vs_range(value: float, low: Optional[float], high: Optional[float]) -> str:
    if low is not None and value < low:
        return "low"
    if high is not None and value > high:
        return "high"
    return "normal"


def trend_direction(values: list[float]) -> str:
    if len(values) < 2:
        return "insufficient_data"
    delta = values[-1] - values[0]
    if abs(delta) < 1e-9:
        return "stable"
    return "increasing" if delta > 0 else "decreasing"
