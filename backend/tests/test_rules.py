"""Tests for the clinical safety rule engine."""
import datetime as dt

from renalguard.clinical.rules import evaluate

T0 = dt.datetime(2025, 1, 15)
T1 = dt.datetime(2025, 6, 20)


def _case():
    return dict(
        patient={"age": 58, "sex": "female"},
        labs_latest={
            "egfr": {"value": 22.8, "unit": "mL/min/1.73m2"},
            "creatinine": {"value": 2.4, "unit": "mg/dL"},
            "uacr": {"value": 480, "unit": "mg/g"},
            "potassium": {"value": 5.9, "unit": "mmol/L"},
            "bicarbonate": {"value": 18, "unit": "mmol/L"},
            "hemoglobin": {"value": 10.2, "unit": "g/dL"},
        },
        trends={
            "egfr": [
                {"at": T0, "value": 32.3},
                {"at": T1, "value": 22.8},
            ]
        },
        vitals_latest={"systolic": {"value": 152}, "diastolic": {"value": 94}},
        vitals_series={"weight_kg": [{"at": T0, "value": 70.0}, {"at": T1, "value": 72.5}]},
        medication_flags=[
            {"code": "metformin", "title": "Metformin and kidney function", "severity": "critical",
             "rationale": "test", "data": {"medication": "Metformin"}}
        ],
        extraction_meta={},
    )


def test_rule_flags_detected():
    res = evaluate(**_case())
    codes = {f["code"] for f in res["flags"]}
    assert "egfr_g4" in codes
    assert "egfr_rapid_decline" in codes
    assert "uacr_a3" in codes
    assert "bp_stage2" in codes
    assert "hyperkalemia" in codes
    assert "metabolic_acidosis" in codes
    assert "weight_gain" in codes
    assert "metformin" in codes
    assert "ckd_chronicity" in codes


def test_highest_severity_and_review():
    res = evaluate(**_case())
    assert res["highest_severity"] == "critical"
    assert res["requires_human_review"] is True
    assert res["flag_count"] == len(res["flags"])


def test_missing_demographics_blocks_egfr():
    case = _case()
    case["patient"] = {"age": None, "sex": "unknown"}
    res = evaluate(**case)
    codes = {f["code"] for f in res["flags"]}
    assert "missing_demographics" in codes


def test_missing_data_note_when_no_uacr():
    case = _case()
    case["labs_latest"].pop("uacr")
    res = evaluate(**case)
    codes = {f["code"] for f in res["flags"]}
    assert "missing_albuminuria" in codes
