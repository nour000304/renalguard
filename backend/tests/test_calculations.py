"""Tests for deterministic clinical calculations."""
from renalguard.clinical.calculations import (
    bp_category,
    ckd_epi_2021,
    creatinine_umol_to_mgdl,
    egfr_stage,
    kdigo_risk,
    percent_change,
    trend_direction,
    uacr_category,
)


def test_ckd_epi_reasonable_range():
    value = ckd_epi_2021(1.0, 50, "male")
    assert value is not None
    assert 85 <= value <= 98


def test_ckd_epi_female_vs_male():
    female = ckd_epi_2021(1.0, 60, "female")
    assert 58 <= female <= 70


def test_ckd_epi_monotonic_in_creatinine():
    low = ckd_epi_2021(1.0, 60, "male")
    high = ckd_epi_2021(2.0, 60, "male")
    assert high < low


def test_ckd_epi_requires_demographics():
    assert ckd_epi_2021(1.0, 60, "unknown") is None
    assert ckd_epi_2021(0, 60, "male") is None


def test_creatinine_unit_conversion():
    assert round(creatinine_umol_to_mgdl(88.4), 3) == 1.0


def test_egfr_stages():
    assert egfr_stage(95)["code"] == "G1"
    assert egfr_stage(75)["code"] == "G2"
    assert egfr_stage(50)["code"] == "G3a"
    assert egfr_stage(35)["code"] == "G3b"
    assert egfr_stage(20)["code"] == "G4"
    assert egfr_stage(10)["code"] == "G5"


def test_uacr_categories():
    assert uacr_category(20)["code"] == "A1"
    assert uacr_category(30)["code"] == "A2"
    assert uacr_category(300)["code"] == "A2"
    assert uacr_category(301)["code"] == "A3"


def test_kdigo_risk():
    assert kdigo_risk("G1", "A1") == "low"
    assert kdigo_risk("G3a", "A2") == "high"
    assert kdigo_risk("G4", "A3") == "very_high"
    assert kdigo_risk(None, "A1") is None


def test_bp_categories():
    assert bp_category(118, 78) == "normal"
    assert bp_category(125, 75) == "elevated"
    assert bp_category(135, 85) == "stage_1"
    assert bp_category(150, 95) == "stage_2"
    assert bp_category(130, 95) == "stage_2"
    assert bp_category(185, 100) == "hypertensive_crisis"


def test_percent_change_and_trend():
    assert percent_change(100, 110) == 10.0
    assert percent_change(0, 10) is None
    assert trend_direction([1, 2, 3]) == "increasing"
    assert trend_direction([3, 2, 1]) == "decreasing"
    assert trend_direction([2]) == "insufficient_data"
