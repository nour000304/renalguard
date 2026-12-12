"""API tests using FastAPI's TestClient."""
from fastapi.testclient import TestClient

from renalguard.api.app import app


def test_health():
    with TestClient(app) as client:
        res = client.get("/api/health")
        assert res.status_code == 200
        assert res.json()["status"] == "ok"


def test_seed_and_dashboard():
    with TestClient(app) as client:
        seed = client.post("/api/seed-demo")
        assert seed.status_code == 200
        patient_id = seed.json()["patient_id"]

        dash = client.get(f"/api/patients/{patient_id}/dashboard")
        assert dash.status_code == 200
        body = dash.json()
        assert body["patient"]["id"] == patient_id
        assert "creatinine" in body["labs_latest"]
        assert body["trends"]["egfr"]  # computed eGFR trend present
        assert body["findings"]
        assert body["tasks"]


def test_run_and_task_approval():
    with TestClient(app) as client:
        patient_id = client.post("/api/seed-demo").json()["patient_id"]
        run = client.post(f"/api/patients/{patient_id}/run")
        assert run.status_code == 200
        assert "Clinical Safety Agent" in run.json()["summaries"]

        tasks = client.get(f"/api/patients/{patient_id}/tasks").json()
        pending = [t for t in tasks if t["status"] == "pending"]
        assert pending

        approve = client.post(f"/api/tasks/{pending[0]['id']}/approve", json={"approved_by": "dr_test"})
        assert approve.status_code == 200
        assert approve.json()["task"]["status"] == "approved"


def test_upload_report():
    with TestClient(app) as client:
        patient_id = client.post("/api/seed-demo").json()["patient_id"]
        import pathlib

        from renalguard.config import get_settings

        pdfs = sorted(pathlib.Path(get_settings().samples_dir).glob("*.pdf"))
        assert pdfs, "sample PDFs should exist"
        with open(pdfs[0], "rb") as fh:
            res = client.post(
                f"/api/patients/{patient_id}/reports",
                files={"file": (pdfs[0].name, fh, "application/pdf")},
            )
        assert res.status_code == 200
        assert res.json()["report"]["filename"] == pdfs[0].name
        assert res.json()["run"]["findings"]
