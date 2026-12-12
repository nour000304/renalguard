"""FastAPI application for RenalGuard AI."""
from __future__ import annotations

import datetime as dt
from contextlib import asynccontextmanager
from io import BytesIO
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.staticfiles import StaticFiles
from pypdf import PdfReader
from sqlalchemy.orm import Session

from .. import __version__
from ..agents.lab_analysis import parse_lab_text
from ..config import get_settings
from ..data.synthetic import build_demo_patient
from ..db import SessionLocal, get_db, init_db, utcnow
from ..models import (
    AgentFinding,
    AgentRun,
    AuditEvent,
    LabResult,
    Medication,
    Notification,
    Patient,
    Report,
    Task,
    VitalReading,
)
from ..orchestrator.runner import build_context, run_pipeline
from ..schemas import (
    AgentRunOut,
    ApproveTaskRequest,
    DashboardOut,
    FindingOut,
    LabResultOut,
    MedicationCreate,
    MedicationOut,
    NotificationOut,
    PatientCreate,
    PatientOut,
    ReportOut,
    TaskOut,
    TrendPoint,
    VitalCreate,
    VitalOut,
)

settings = get_settings()

DEFAULT_UNITS = {
    "systolic": "mmHg",
    "diastolic": "mmHg",
    "weight_kg": "kg",
    "heart_rate": "bpm",
    "temperature": "C",
    "spo2": "%",
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="RenalGuard AI", version=__version__, lifespan=lifespan)


def _get_patient(db: Session, patient_id: int) -> Patient:
    patient = db.get(Patient, patient_id)
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    return patient


def _audit(db: Session, patient_id: Optional[int], actor: str, action: str, details: dict) -> None:
    from ..utils import jsonable

    db.add(AuditEvent(patient_id=patient_id, actor=actor, action=action, details=jsonable(details)))


# ---------------------- Health ----------------------
@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "version": __version__, "llm_provider": settings.llm_provider}


# ---------------------- Patients ----------------------
@app.post("/api/patients", response_model=PatientOut)
def create_patient(payload: PatientCreate, db: Session = Depends(get_db)) -> Patient:
    patient = Patient(**payload.model_dump())
    db.add(patient)
    _audit(db, None, actor="system", action="patient_created", details={"name": payload.name})
    db.commit()
    db.refresh(patient)
    return patient


@app.get("/api/patients", response_model=list[PatientOut])
def list_patients(db: Session = Depends(get_db)) -> list[Patient]:
    return db.query(Patient).order_by(Patient.created_at.desc()).all()


@app.get("/api/patients/{patient_id}", response_model=PatientOut)
def get_patient(patient_id: int, db: Session = Depends(get_db)) -> Patient:
    return _get_patient(db, patient_id)


# ---------------------- Vitals ----------------------
@app.post("/api/patients/{patient_id}/vitals", response_model=VitalOut)
def add_vital(patient_id: int, payload: VitalCreate, db: Session = Depends(get_db)) -> VitalReading:
    _get_patient(db, patient_id)
    vital = VitalReading(
        patient_id=patient_id,
        kind=payload.kind,
        value=payload.value,
        unit=payload.unit or DEFAULT_UNITS.get(payload.kind, ""),
        measured_at=payload.measured_at or utcnow(),
        source=payload.source,
        quality=payload.quality,
        notes=payload.notes,
    )
    db.add(vital)
    _audit(db, patient_id, actor="device", action="vital_recorded",
           details={"kind": payload.kind, "value": payload.value, "source": payload.source})
    db.commit()
    db.refresh(vital)
    return vital


@app.get("/api/patients/{patient_id}/vitals", response_model=list[VitalOut])
def list_vitals(patient_id: int, db: Session = Depends(get_db)) -> list[VitalReading]:
    _get_patient(db, patient_id)
    return (
        db.query(VitalReading)
        .filter(VitalReading.patient_id == patient_id)
        .order_by(VitalReading.measured_at.asc())
        .all()
    )


# ---------------------- Medications ----------------------
@app.post("/api/patients/{patient_id}/medications", response_model=MedicationOut)
def add_medication(patient_id: int, payload: MedicationCreate, db: Session = Depends(get_db)) -> Medication:
    _get_patient(db, patient_id)
    med = Medication(patient_id=patient_id, **payload.model_dump())
    db.add(med)
    _audit(db, patient_id, actor="clinician", action="medication_added", details={"name": payload.name})
    db.commit()
    db.refresh(med)
    return med


@app.get("/api/patients/{patient_id}/medications", response_model=list[MedicationOut])
def list_medications(patient_id: int, db: Session = Depends(get_db)) -> list[Medication]:
    _get_patient(db, patient_id)
    return db.query(Medication).filter(Medication.patient_id == patient_id).all()


# ---------------------- Reports / upload ----------------------
def _ingest_pdf(db: Session, patient: Patient, data: bytes, filename: str) -> Report:
    try:
        reader = PdfReader(BytesIO(data))
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
    except Exception as exc:  # pragma: no cover - defensive
        raise HTTPException(status_code=400, detail=f"Could not read PDF: {exc}") from exc
    parsed = parse_lab_text(text)
    report = Report(
        patient_id=patient.id,
        filename=filename,
        content_type="application/pdf",
        raw_text=text,
        extraction_meta=parsed["meta"],
    )
    db.add(report)
    db.flush()
    for lab in parsed["labs"]:
        db.add(
            LabResult(
                patient_id=patient.id,
                report_id=report.id,
                analyte=lab["analyte"],
                display_name=lab["display_name"],
                value=lab["value"],
                unit=lab["unit"],
                ref_low=lab["ref_low"],
                ref_high=lab["ref_high"],
                collected_at=lab["collected_at"],
                page=lab["page"],
                confidence=lab["confidence"],
                status="extracted",
                raw_text=lab["raw_text"],
            )
        )
    _audit(db, patient.id, actor="Lab Analysis Agent", action="report_ingested",
           details={"filename": filename, "values": len(parsed["labs"])})
    db.commit()
    db.refresh(report)
    return report


@app.post("/api/patients/{patient_id}/reports")
async def upload_report(
    patient_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> dict:
    patient = _get_patient(db, patient_id)
    data = await file.read()
    report = _ingest_pdf(db, patient, data, file.filename or "report.pdf")
    result = run_pipeline(db, patient, report_id=report.id, trigger="report_upload")
    return {
        "report": ReportOut.model_validate(report).model_dump(),
        "run": result,
    }


@app.get("/api/patients/{patient_id}/reports", response_model=list[ReportOut])
def list_reports(patient_id: int, db: Session = Depends(get_db)) -> list[Report]:
    _get_patient(db, patient_id)
    return (
        db.query(Report)
        .filter(Report.patient_id == patient_id)
        .order_by(Report.uploaded_at.desc())
        .all()
    )


@app.get("/api/patients/{patient_id}/labs", response_model=list[LabResultOut])
def list_labs(patient_id: int, db: Session = Depends(get_db)) -> list[LabResult]:
    _get_patient(db, patient_id)
    return (
        db.query(LabResult)
        .filter(LabResult.patient_id == patient_id)
        .order_by(LabResult.collected_at.asc())
        .all()
    )


# ---------------------- Run pipeline ----------------------
@app.post("/api/patients/{patient_id}/run")
def run(patient_id: int, trigger: str = "manual", db: Session = Depends(get_db)) -> dict:
    patient = _get_patient(db, patient_id)
    return run_pipeline(db, patient, trigger=trigger)


# ---------------------- Dashboard ----------------------
@app.get("/api/patients/{patient_id}/dashboard", response_model=DashboardOut)
def dashboard(patient_id: int, db: Session = Depends(get_db)) -> DashboardOut:
    patient = _get_patient(db, patient_id)
    ctx = build_context(db, patient)

    labs = (
        db.query(LabResult)
        .filter(LabResult.patient_id == patient_id, LabResult.status != "rejected")
        .order_by(LabResult.collected_at.asc())
        .all()
    )
    latest_rows: dict[str, LabResult] = {}
    for lab in labs:
        latest_rows[lab.analyte] = lab

    trends: dict[str, list[TrendPoint]] = {
        analyte: [TrendPoint(at=p["at"], value=p["value"], unit=p.get("unit")) for p in points]
        for analyte, points in ctx.trends().items()
    }
    vitals = {
        kind: [TrendPoint(at=p["at"], value=p["value"], unit=p.get("unit")) for p in points]
        for kind, points in ctx.vitals_series().items()
    }

    latest_run = (
        db.query(AgentRun)
        .filter(AgentRun.patient_id == patient_id)
        .order_by(AgentRun.started_at.desc())
        .first()
    )
    findings: list[AgentFinding] = []
    if latest_run:
        findings = (
            db.query(AgentFinding)
            .filter(AgentFinding.run_id == latest_run.run_id)
            .order_by(AgentFinding.id.asc())
            .all()
        )

    tasks = (
        db.query(Task)
        .filter(Task.patient_id == patient_id)
        .order_by(Task.created_at.desc())
        .all()
    )
    notifications = (
        db.query(Notification)
        .filter(Notification.patient_id == patient_id)
        .order_by(Notification.created_at.desc())
        .all()
    )
    meds = db.query(Medication).filter(Medication.patient_id == patient_id).all()

    return DashboardOut(
        patient=PatientOut.model_validate(patient),
        labs_latest={k: LabResultOut.model_validate(v) for k, v in latest_rows.items()},
        trends=trends,
        vitals=vitals,
        medications=[MedicationOut.model_validate(m) for m in meds],
        findings=[FindingOut.model_validate(f) for f in findings],
        tasks=[TaskOut.model_validate(t) for t in tasks],
        notifications=[NotificationOut.model_validate(n) for n in notifications],
        latest_run=AgentRunOut.model_validate(latest_run) if latest_run else None,
    )


# ---------------------- Findings ----------------------
@app.get("/api/patients/{patient_id}/findings", response_model=list[FindingOut])
def list_findings(patient_id: int, db: Session = Depends(get_db)) -> list[AgentFinding]:
    _get_patient(db, patient_id)
    latest_run = (
        db.query(AgentRun)
        .filter(AgentRun.patient_id == patient_id)
        .order_by(AgentRun.started_at.desc())
        .first()
    )
    if not latest_run:
        return []
    return (
        db.query(AgentFinding)
        .filter(AgentFinding.run_id == latest_run.run_id)
        .order_by(AgentFinding.id.asc())
        .all()
    )


# ---------------------- Tasks & notifications ----------------------
@app.get("/api/patients/{patient_id}/tasks", response_model=list[TaskOut])
def list_tasks(patient_id: int, db: Session = Depends(get_db)) -> list[Task]:
    _get_patient(db, patient_id)
    return db.query(Task).filter(Task.patient_id == patient_id).order_by(Task.created_at.desc()).all()


@app.get("/api/patients/{patient_id}/notifications", response_model=list[NotificationOut])
def list_notifications(patient_id: int, db: Session = Depends(get_db)) -> list[Notification]:
    _get_patient(db, patient_id)
    return (
        db.query(Notification)
        .filter(Notification.patient_id == patient_id)
        .order_by(Notification.created_at.desc())
        .all()
    )


@app.post("/api/tasks/{task_id}/approve")
def approve_task(task_id: int, payload: ApproveTaskRequest, db: Session = Depends(get_db)) -> dict:
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    task.status = "approved"
    task.approved_by = payload.approved_by
    task.approved_at = utcnow()
    notifications = db.query(Notification).filter(Notification.task_id == task.id).all()
    for n in notifications:
        n.status = "sent" if n.channel == "in_app" else "approved"
        if n.status == "sent":
            n.sent_at = utcnow()
    _audit(db, task.patient_id, actor=payload.approved_by, action="task_approved",
           details={"task_id": task.id, "notifications": len(notifications)})
    db.commit()
    return {
        "task": TaskOut.model_validate(task).model_dump(),
        "notifications": [NotificationOut.model_validate(n).model_dump() for n in notifications],
    }


@app.post("/api/tasks/{task_id}/complete", response_model=TaskOut)
def complete_task(task_id: int, db: Session = Depends(get_db)) -> Task:
    task = db.get(Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    task.status = "completed"
    task.completed_at = utcnow()
    _audit(db, task.patient_id, actor="clinician", action="task_completed", details={"task_id": task.id})
    db.commit()
    db.refresh(task)
    return task


# ---------------------- Audit ----------------------
@app.get("/api/patients/{patient_id}/audit")
def list_audit(patient_id: int, db: Session = Depends(get_db)) -> list[dict]:
    _get_patient(db, patient_id)
    events = (
        db.query(AuditEvent)
        .filter(AuditEvent.patient_id == patient_id)
        .order_by(AuditEvent.created_at.desc())
        .all()
    )
    return [
        {
            "id": e.id,
            "run_id": e.run_id,
            "actor": e.actor,
            "action": e.action,
            "details": e.details,
            "created_at": e.created_at.isoformat() if e.created_at else None,
        }
        for e in events
    ]


# ---------------------- Demo seed ----------------------
@app.post("/api/seed-demo")
def seed_demo(db: Session = Depends(get_db)) -> dict:
    patient = build_demo_patient(db)
    result = run_pipeline(db, patient, trigger="demo_seed")
    return {"patient_id": patient.id, "run": result}


# ---------------------- Frontend (static) ----------------------
if settings.frontend_dir.exists():
    app.mount("/", StaticFiles(directory=str(settings.frontend_dir), html=True), name="frontend")

