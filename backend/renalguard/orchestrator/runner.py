"""Pipeline runner: load a patient case, run the agents, persist results."""
from __future__ import annotations

import uuid
from typing import Any, Optional

from sqlalchemy.orm import Session

from ..agents.base import CaseContext
from ..config import get_settings
from ..db import utcnow
from ..llm.factory import get_llm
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
from ..utils import jsonable
from .graph import run_graph


def _audit(db: Session, patient_id: Optional[int], run_id: Optional[str], actor: str, action: str, details: dict) -> None:
    db.add(
        AuditEvent(
            patient_id=patient_id,
            run_id=run_id,
            actor=actor,
            action=action,
            details=jsonable(details),
        )
    )


def build_context(db: Session, patient: Patient, report_id: Optional[int] = None) -> CaseContext:
    labs = (
        db.query(LabResult)
        .filter(LabResult.patient_id == patient.id, LabResult.status != "rejected")
        .order_by(LabResult.collected_at.asc())
        .all()
    )
    vitals = (
        db.query(VitalReading)
        .filter(VitalReading.patient_id == patient.id)
        .order_by(VitalReading.measured_at.asc())
        .all()
    )
    meds = db.query(Medication).filter(Medication.patient_id == patient.id).all()

    report: Optional[Report] = None
    if report_id is not None:
        report = db.get(Report, report_id)
    if report is None:
        report = (
            db.query(Report)
            .filter(Report.patient_id == patient.id)
            .order_by(Report.uploaded_at.desc())
            .first()
        )

    ctx = CaseContext(
        patient={
            "id": patient.id,
            "name": patient.name,
            "age": patient.age,
            "sex": patient.sex,
            "diagnoses": patient.diagnoses or [],
            "comorbidities": patient.comorbidities or [],
        },
        labs=[
            {
                "id": lab.id,
                "analyte": lab.analyte,
                "display_name": lab.display_name,
                "value": lab.value,
                "unit": lab.unit,
                "ref_low": lab.ref_low,
                "ref_high": lab.ref_high,
                "collected_at": lab.collected_at,
                "page": lab.page,
                "confidence": lab.confidence,
                "status": lab.status,
                "report_id": lab.report_id,
            }
            for lab in labs
        ],
        vitals=[
            {
                "kind": v.kind,
                "value": v.value,
                "unit": v.unit,
                "measured_at": v.measured_at,
                "source": v.source,
                "quality": v.quality,
            }
            for v in vitals
        ],
        medications=[
            {"name": m.name, "dose": m.dose, "frequency": m.frequency, "status": m.status}
            for m in meds
        ],
        report_text=report.raw_text if report else None,
        report_id=report.id if report else None,
        extraction_meta=(report.extraction_meta if report and report.extraction_meta else {}),
        llm=get_llm(),
    )
    return ctx


def run_pipeline(
    db: Session,
    patient: Patient,
    report_id: Optional[int] = None,
    trigger: str = "manual",
) -> dict[str, Any]:
    settings = get_settings()
    run_id = uuid.uuid4().hex
    run = AgentRun(run_id=run_id, patient_id=patient.id, trigger=trigger, status="running")
    db.add(run)
    db.flush()
    _audit(db, patient.id, run_id, actor="Orchestrator", action="run_started", details={"trigger": trigger})

    ctx = build_context(db, patient, report_id)
    try:
        result = run_graph(ctx)
    except Exception as exc:  # pragma: no cover - defensive
        run.status = "failed"
        run.finished_at = utcnow()
        run.data = {"error": str(exc)}
        _audit(db, patient.id, run_id, actor="Orchestrator", action="run_failed", details={"error": str(exc)})
        db.commit()
        raise

    persisted_findings: list[AgentFinding] = []
    for agent_name, output in ctx.prior.items():
        for finding in output.findings:
            row = AgentFinding(
                run_id=run_id,
                patient_id=patient.id,
                agent=finding.agent,
                title=finding.title,
                summary=finding.summary,
                severity=finding.severity,
                requires_review=finding.requires_review,
                data=jsonable(finding.data),
                sources=jsonable(finding.sources),
            )
            db.add(row)
            persisted_findings.append(row)

    task_row: Optional[Task] = None
    notification_row: Optional[Notification] = None
    care = ctx.prior.get("Care Coordination Agent")
    if care:
        task_spec = care.data.get("task") or {}
        task_row = Task(
            patient_id=patient.id,
            title=task_spec.get("title", f"Review RenalGuard findings for {patient.name}"),
            description=task_spec.get("description"),
            priority=task_spec.get("priority", "normal"),
            status="pending",
            requires_approval=task_spec.get("requires_approval", settings.require_clinician_approval),
            created_by="Care Coordination Agent",
        )
        db.add(task_row)
        db.flush()
        notif_spec = care.data.get("notification") or {}
        if notif_spec:
            notification_row = Notification(
                patient_id=patient.id,
                task_id=task_row.id,
                channel=notif_spec.get("channel", "in_app"),
                subject=notif_spec.get("subject", "RenalGuard review task"),
                body=notif_spec.get("body", ""),
                status="draft",
            )
            db.add(notification_row)

    safety = ctx.prior.get("Clinical Safety Agent")
    run.status = "completed"
    run.finished_at = utcnow()
    run.data = jsonable(
        {
            "run_id": run_id,
            "log": result.get("log", []),
            "summaries": {name: out.summary for name, out in ctx.prior.items()},
            "safety": safety.data if safety else {},
            "task_id": task_row.id if task_row else None,
            "notification_id": notification_row.id if notification_row else None,
        }
    )
    _audit(
        db,
        patient.id,
        run_id,
        actor="Orchestrator",
        action="run_completed",
        details={"agents": result.get("log", []), "task_id": task_row.id if task_row else None},
    )
    db.commit()

    return {
        "run_id": run_id,
        "patient_id": patient.id,
        "agents_run": result.get("log", []),
        "summaries": {name: out.summary for name, out in ctx.prior.items()},
        "findings": [
            {
                "id": f.id,
                "agent": f.agent,
                "title": f.title,
                "summary": f.summary,
                "severity": f.severity,
                "requires_review": f.requires_review,
                "data": f.data,
                "sources": f.sources,
            }
            for f in persisted_findings
        ],
        "task_id": task_row.id if task_row else None,
        "notification_id": notification_row.id if notification_row else None,
        "safety": safety.data if safety else {},
    }
