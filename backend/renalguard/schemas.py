"""Pydantic API schemas."""
from __future__ import annotations

import datetime as dt
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

Severity = Literal["info", "low", "moderate", "high", "critical"]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- Patients ----------
class PatientCreate(BaseModel):
    name: str
    age: Optional[int] = None
    sex: Literal["male", "female", "unknown"] = "unknown"
    diagnoses: list[str] = Field(default_factory=list)
    comorbidities: list[str] = Field(default_factory=list)
    notes: Optional[str] = None


class PatientOut(ORMModel):
    id: int
    name: str
    age: Optional[int]
    sex: str
    diagnoses: list[str]
    comorbidities: list[str]
    notes: Optional[str]
    created_at: dt.datetime


# ---------- Vitals ----------
class VitalCreate(BaseModel):
    kind: Literal["systolic", "diastolic", "weight_kg", "heart_rate", "temperature", "spo2"]
    value: float
    unit: Optional[str] = None
    measured_at: Optional[dt.datetime] = None
    source: Literal["manual", "esp32", "device"] = "manual"
    quality: Literal["ok", "suspect"] = "ok"
    notes: Optional[str] = None


class VitalOut(ORMModel):
    id: int
    kind: str
    value: float
    unit: str
    measured_at: dt.datetime
    source: str
    quality: str
    notes: Optional[str]


# ---------- Medications ----------
class MedicationCreate(BaseModel):
    name: str
    dose: Optional[str] = None
    frequency: Optional[str] = None
    status: Literal["active", "stopped", "unknown"] = "active"
    notes: Optional[str] = None


class MedicationOut(ORMModel):
    id: int
    name: str
    dose: Optional[str]
    frequency: Optional[str]
    status: str
    notes: Optional[str]


# ---------- Labs / reports ----------
class LabResultOut(ORMModel):
    id: int
    analyte: str
    display_name: str
    value: float
    unit: str
    ref_low: Optional[float]
    ref_high: Optional[float]
    collected_at: dt.datetime
    page: Optional[int]
    confidence: float
    status: str
    raw_text: Optional[str]


class ReportOut(ORMModel):
    id: int
    patient_id: int
    filename: str
    content_type: Optional[str]
    uploaded_at: dt.datetime
    extraction_meta: dict[str, Any]


# ---------- Findings / runs ----------
class FindingOut(ORMModel):
    id: int
    agent: str
    title: str
    summary: str
    severity: str
    requires_review: bool
    data: dict[str, Any]
    sources: list[dict[str, Any]]
    created_at: dt.datetime


class AgentRunOut(ORMModel):
    id: int
    run_id: str
    patient_id: int
    trigger: str
    status: str
    started_at: dt.datetime
    finished_at: Optional[dt.datetime]
    data: dict[str, Any]


# ---------- Tasks / notifications ----------
class TaskOut(ORMModel):
    id: int
    title: str
    description: Optional[str]
    priority: str
    status: str
    requires_approval: bool
    created_by: str
    created_at: dt.datetime
    due_at: Optional[dt.datetime]
    approved_by: Optional[str]
    approved_at: Optional[dt.datetime]
    completed_at: Optional[dt.datetime]


class NotificationOut(ORMModel):
    id: int
    task_id: Optional[int]
    channel: str
    subject: str
    body: str
    status: str
    created_at: dt.datetime
    sent_at: Optional[dt.datetime]


class ApproveTaskRequest(BaseModel):
    approved_by: str = "clinician"


# ---------- Dashboard aggregate ----------
class TrendPoint(BaseModel):
    at: dt.datetime
    value: float
    unit: Optional[str] = None


class DashboardOut(BaseModel):
    patient: PatientOut
    labs_latest: dict[str, LabResultOut] = Field(default_factory=dict)
    trends: dict[str, list[TrendPoint]] = Field(default_factory=dict)
    vitals: dict[str, list[TrendPoint]] = Field(default_factory=dict)
    medications: list[MedicationOut] = Field(default_factory=list)
    findings: list[FindingOut] = Field(default_factory=list)
    tasks: list[TaskOut] = Field(default_factory=list)
    notifications: list[NotificationOut] = Field(default_factory=list)
    latest_run: Optional[AgentRunOut] = None


class RunRequest(BaseModel):
    trigger: str = "manual"
