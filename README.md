# RenalGuard AI

An IoT-ready, multi-agent clinical decision-support prototype for **Chronic Kidney
Disease (CKD)** management, built from the team proposal
`RenalGuard_AI_Project_Proposal.pdf`.

RenalGuard combines home measurements (blood pressure, weight, device telemetry)
with uploaded laboratory reports into a **longitudinal patient kidney profile**.
Specialized AI agents analyze the case, retrieve clinical evidence, flag issues
for professional review, and prepare an **approved-by-clinician** follow-up task.

> ⚠️ **Prototype only.** Synthetic data. Not a medical device. It does not
> diagnose, prescribe, or change treatment. All actions require clinician review.

---

## What it implements (from the proposal)

| Proposal feature | Implementation |
|---|---|
| Lab Analysis Agent | `agents/lab_analysis.py` — parses lab report PDFs, extracts values with units, reference ranges, source line, and a per-value confidence. Low-confidence / missing-unit fields are surfaced for confirmation. |
| Progression Agent | `agents/progression.py` — compares ≥2 time points for eGFR, creatinine, UACR, potassium, hemoglobin, BP, weight and produces a trend summary. |
| Medication Safety Agent | `agents/medication_safety.py` — checks a curated set of kidney-relevant medication concerns (NSAIDs, metformin thresholds, RAS inhibitors, SGLT2i, potassium-sparing drugs, nephrotoxins). Flags only, never changes doses. |
| Medical Research Agent | `agents/research.py` + `rag/` — offline BM25-style retrieval over a curated KDIGO/NIDDK guideline library with citations. |
| Clinical Safety Agent | `agents/clinical_safety.py` + `clinical/rules.py` — transparent rule engine (eGFR stages, rapid decline, albuminuria, BP, potassium, bicarbonate, hemoglobin, weight, medications) producing an escalation decision. |
| Care Coordination Agent | `agents/care_coordination.py` — drafts a clinician review task and a patient reminder; nothing is sent until approved. |
| Lifestyle Support Agent | `agents/lifestyle.py` — clinician-approved education only; no restrictive diet/fluid prescriptions. |
| LangGraph orchestration | `orchestrator/graph.py` — routed agent graph with a deterministic sequential fallback. |
| FastAPI backend | `api/app.py` — REST API for patients, vitals, meds, reports, runs, dashboard, tasks, audit. |
| Deterministic calculations | `clinical/calculations.py` — CKD-EPI 2021 eGFR, G/A staging, KDIGO risk, BP categories. |
| Clinician + patient dashboards | `frontend/index.html` — React + Recharts UI (trends, findings, evidence, tasks, approvals). |
| Longitudinal data model | `models.py` — patients, reports, labs, vitals, medications, tasks, notifications, agent runs/findings, audit events. |
| FHIR-friendly & PostgreSQL-ready | SQLAlchemy models; set `DATABASE_URL` to PostgreSQL for production. |

---

## Architecture

```
                ┌──────────────────────────────────────────────────────┐
   ESP32 / BP / │  FastAPI backend (api/app.py)                          │
   scale  ─────▶│  • validates payloads, stores readings & reports       │
   PDF upload ─▶│  • Lab Analysis Agent extracts values → LabResult rows  │
                └───────────────┬──────────────────────────────────────┘
                                │ event
                                ▼
                ┌──────────────────────────────────────────────────────┐
                │  LangGraph orchestrator (orchestrator/graph.py)        │
                │  Lab ▶ Progression ▶[Medication]▶ Research ▶ Lifestyle  │
                │                                   ▶ Safety ▶ Care      │
                └───────────────┬──────────────────────────────────────┘
                                │ structured findings + audit
                                ▼
   Clinician dashboard ◀── AgentRun / AgentFinding / Task / Notification
   Patient view        ◀── trends, education, approved reminders
```

---

## Tech stack

- **Python 3.13**, **FastAPI**, **Uvicorn**
- **LangGraph** for agent orchestration
- **SQLAlchemy** (SQLite by default, PostgreSQL via `DATABASE_URL`)
- **pypdf** for PDF text extraction; **reportlab** for synthetic demo PDFs
- **React + Recharts** dashboard (single-page, served by FastAPI)
- Deterministic, offline **LLM provider** by default; optional OpenAI phrasing

---

## Quick start (Windows PowerShell)

```powershell
cd C:\Users\nourt\renalguard-ai
.\.venv\Scripts\Activate.ps1      # venv already created
# (re)install deps if needed:
uv pip install --python .venv\Scripts\python.exe -r requirements.txt

cd backend
..\.venv\Scripts\python.exe -m uvicorn renalguard.api.app:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000** — on first load the app auto-seeds a synthetic
demo patient (two lab reports, vitals, medications) and runs the full agent
pipeline. Use **Upload lab PDF**, **Add reading**, **Re-run analysis**, and
**Approve / Complete** to drive the workflow.

Pre-generated sample reports are in `samples/`.

> The dashboard loads React/Recharts from a CDN, so the browser needs internet
> on first load. The backend and all agents run fully offline.

---

## API overview

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Liveness + version |
| POST | `/api/patients` | Create patient |
| GET | `/api/patients` | List patients |
| POST | `/api/patients/{id}/vitals` | Record BP / weight / HR / SpO2 (manual or device) |
| POST | `/api/patients/{id}/medications` | Add medication |
| POST | `/api/patients/{id}/reports` | Upload lab PDF → extract → run pipeline |
| POST | `/api/patients/{id}/run` | Run the agent pipeline on latest data |
| GET | `/api/patients/{id}/dashboard` | Aggregated clinician/patient view |
| GET | `/api/patients/{id}/findings` | Latest run findings |
| GET | `/api/patients/{id}/tasks` | Tasks |
| POST | `/api/tasks/{id}/approve` | Clinician approves task (sends in-app reminder) |
| POST | `/api/tasks/{id}/complete` | Mark task complete |
| GET | `/api/patients/{id}/audit` | Audit trail |
| POST | `/api/seed-demo` | Create + analyze the synthetic demo patient |

Interactive API docs: **http://127.0.0.1:8000/docs**

---

## Tests

```powershell
cd C:\Users\nourt\renalguard-ai\backend
..\.venv\Scripts\python.exe -m pytest -q
```

Covers calculations, the lab parser, the safety rule engine, the full
multi-agent pipeline, and the API (seed, run, dashboard, approval, PDF upload).

---

## Configuration

Copy `.env.example` to `.env` to override defaults:

- `DATABASE_URL` — default `sqlite:///./data/renalguard.db`; use
  `postgresql+psycopg://user:pass@host:5432/renalguard` for PostgreSQL.
- `LLM_PROVIDER` — `offline` (default, deterministic) or `openai`.
- `OPENAI_API_KEY` / `OPENAI_MODEL` — only when `LLM_PROVIDER=openai`.
- `REQUIRE_CLINICIAN_APPROVAL` — default `true`.

---

## Project structure

```
renalguard-ai/
├─ backend/
│  ├─ renalguard/
│  │  ├─ api/app.py            FastAPI app + endpoints
│  │  ├─ agents/               7 specialist agents + base/context
│  │  ├─ orchestrator/         LangGraph graph + runner + state
│  │  ├─ clinical/             calculations + safety rules
│  │  ├─ rag/                  curated guideline corpus + retriever
│  │  ├─ llm/                  offline + optional OpenAI providers
│  │  ├─ data/synthetic.py     synthetic demo patient + PDF generation
│  │  ├─ models.py             SQLAlchemy models
│  │  ├─ schemas.py            Pydantic schemas
│  │  └─ config.py, db.py, utils.py
│  ├─ tests/                   pytest suite
│  └─ run.py
├─ frontend/index.html         React + Recharts dashboard
├─ samples/                    generated synthetic lab PDFs
├─ data/                       SQLite database (gitignored)
└─ requirements.txt
```

---

## Clinical safety & limitations

- No autonomous diagnosis and no autonomous treatment changes.
- A single abnormal result does not define CKD; persistence over ≥3 months matters.
- Low-confidence extraction, missing units, and conflicting data trigger
  confirmation rather than guesses.
- Every agent action is recorded in the audit trail; notifications are drafts
  until a clinician approves the task.
- Home sensors (e.g. MAX30102 heart rate) are supplementary and **not**
  clinical-grade; they do not measure kidney function.

Primary references: KDIGO 2024 CKD guideline, NIDDK, HL7 FHIR.
