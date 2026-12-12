"""End-to-end test of the multi-agent pipeline."""
from renalguard.data.synthetic import build_demo_patient
from renalguard.db import SessionLocal, init_db
from renalguard.orchestrator.runner import run_pipeline

EXPECTED_AGENTS = [
    "Lab Analysis Agent",
    "Progression Agent",
    "Medication Safety Agent",
    "Medical Research Agent",
    "Lifestyle Support Agent",
    "Clinical Safety Agent",
    "Care Coordination Agent",
]


def test_pipeline_runs_all_agents_and_escalates():
    init_db()
    db = SessionLocal()
    try:
        patient = build_demo_patient(db)
        result = run_pipeline(db, patient, trigger="test")
    finally:
        db.close()

    assert result["agents_run"] == EXPECTED_AGENTS
    assert result["safety"]["highest_severity"] == "critical"
    assert result["safety"]["requires_human_review"] is True

    codes = {f.get("code") for f in result["safety"]["flags"]}
    assert "egfr_rapid_decline" in codes
    assert "uacr_a3" in codes
    assert "metformin" in codes

    assert result["task_id"] is not None
    assert result["notification_id"] is not None
    assert "Care Coordination Agent" in result["summaries"]


def test_pipeline_computes_egfr_trend():
    init_db()
    db = SessionLocal()
    try:
        patient = build_demo_patient(db)
        result = run_pipeline(db, patient, trigger="test")
    finally:
        db.close()

    progression = None
    for f in result["findings"]:
        if f["agent"] == "Progression Agent" and f["title"] == "Longitudinal comparison":
            progression = f
            break
    assert progression is not None
    egfr_trend = [t for t in progression["data"]["lab_trends"] if t["analyte"] == "egfr"][0]
    assert egfr_trend["last"]["value"] < egfr_trend["first"]["value"]
