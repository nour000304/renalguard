"""Tests for the laboratory text parser."""
from renalguard.agents.lab_analysis import parse_lab_text

SAMPLE = """RenalGuard AI - Synthetic Laboratory Report
Collected: 2025-06-20
Serum creatinine 2.4 mg/dL (0.6 - 1.2)
UACR 480 mg/g (0 - 30)
Potassium 5.9 mmol/L (3.5 - 5.1)
Bicarbonate 18 mmol/L (22 - 29)
Hemoglobin 10.2 g/dL (12.0 - 17.5)
"""


def test_parse_core_values():
    res = parse_lab_text(SAMPLE)
    labs = {l["analyte"]: l for l in res["labs"]}
    assert labs["creatinine"]["value"] == 2.4
    assert labs["creatinine"]["unit"] == "mg/dL"
    assert labs["creatinine"]["ref_low"] == 0.6
    assert labs["creatinine"]["ref_high"] == 1.2
    assert labs["uacr"]["value"] == 480
    assert labs["potassium"]["value"] == 5.9
    assert labs["potassium"]["unit"] == "mmol/L"
    assert labs["bicarbonate"]["value"] == 18
    assert labs["hemoglobin"]["unit"] == "g/dL"


def test_parse_report_date():
    res = parse_lab_text(SAMPLE)
    assert res["meta"]["report_date"].startswith("2025-06-20")


def test_parse_confidence_high_with_units_and_ranges():
    res = parse_lab_text(SAMPLE)
    labs = {l["analyte"]: l for l in res["labs"]}
    assert labs["creatinine"]["confidence"] >= 0.6
    assert res["meta"]["low_confidence_fields"] == []


def test_creatinine_umol_conversion():
    res = parse_lab_text("Creatinine 150 umol/L (60 - 110)\n")
    lab = res["labs"][0]
    assert abs(lab["value"] - round(150 / 88.4, 3)) < 1e-6
    assert lab["unit"] == "mg/dL"
    assert lab["ref_low"] < 1.0  # converted to mg/dL


def test_missing_unit_flags_low_confidence():
    res = parse_lab_text("Potassium 5.9\n")
    assert res["labs"][0]["confidence"] < 0.6
    assert res["meta"]["missing_units"]


def test_uacr_not_confused_with_creatinine():
    res = parse_lab_text("Albumin/Creatinine ratio 350 mg/g (0 - 30)\n")
    analytes = {l["analyte"] for l in res["labs"]}
    assert "uacr" in analytes
    assert "creatinine" not in analytes
