"""Curated, paraphrased clinical knowledge base.

These snippets are short paraphrases of publicly available guidance, provided to
support evidence retrieval in the prototype. They are not a substitute for the
full source guidelines or for clinical judgement.

Primary sources:
- KDIGO 2024 Clinical Practice Guideline for the Evaluation and Management of CKD
  https://kdigo.org/guidelines/ckd-evaluation-and-management/
- NIDDK kidney disease information
  https://www.niddk.nih.gov/health-information/kidney-disease
"""
from __future__ import annotations

GUIDELINES: list[dict] = [
    {
        "id": "ckd-definition",
        "title": "Definition and chronicity of CKD",
        "source": "KDIGO 2024 CKD Guideline (paraphrase)",
        "url": "https://kdigo.org/guidelines/ckd-evaluation-and-management/",
        "tags": ["definition", "chronicity", "diagnosis"],
        "text": (
            "CKD is defined by abnormalities of kidney structure or function present for at "
            "least three months, with implications for health. A single abnormal eGFR or "
            "albuminuria result does not by itself establish CKD; persistence and clinical "
            "context must be considered."
        ),
    },
    {
        "id": "gfr-categories",
        "title": "GFR (G) categories",
        "source": "KDIGO 2024 CKD Guideline (paraphrase)",
        "url": "https://kdigo.org/guidelines/ckd-evaluation-and-management/",
        "tags": ["egfr", "gfr", "staging", "G1", "G2", "G3", "G4", "G5"],
        "text": (
            "GFR is categorized G1 (>=90), G2 (60-89), G3a (45-59), G3b (30-44), G4 (15-29), "
            "and G5 (<15 mL/min/1.73 m2). Lower categories indicate progressively reduced "
            "kidney function and generally warrant closer monitoring and review."
        ),
    },
    {
        "id": "albuminuria-categories",
        "title": "Albuminuria (A) categories",
        "source": "KDIGO 2024 CKD Guideline (paraphrase)",
        "url": "https://kdigo.org/guidelines/ckd-evaluation-and-management/",
        "tags": ["uacr", "albuminuria", "A1", "A2", "A3", "proteinuria"],
        "text": (
            "Albuminuria is categorized by urine albumin-to-creatinine ratio (UACR): A1 (<30 "
            "mg/g, normal to mildly increased), A2 (30-300 mg/g, moderately increased), and A3 "
            "(>300 mg/g, severely increased). Higher albuminuria is associated with faster "
            "progression and higher cardiovascular risk."
        ),
    },
    {
        "id": "risk-heatmap",
        "title": "Combining GFR and albuminuria for risk",
        "source": "KDIGO 2024 CKD Guideline (paraphrase)",
        "url": "https://kdigo.org/guidelines/ckd-evaluation-and-management/",
        "tags": ["risk", "staging", "monitoring", "prognosis"],
        "text": (
            "KDIGO risk classification combines the GFR (G) and albuminuria (A) categories. "
            "Increasing severity in either dimension raises the risk of progression, kidney "
            "failure, and cardiovascular events, and typically implies more frequent monitoring."
        ),
    },
    {
        "id": "monitoring-frequency",
        "title": "Monitoring frequency by risk",
        "source": "KDIGO 2024 CKD Guideline (paraphrase)",
        "url": "https://kdigo.org/guidelines/ckd-evaluation-and-management/",
        "tags": ["monitoring", "follow-up", "egfr", "uacr"],
        "text": (
            "Monitoring frequency of eGFR and albuminuria is guided by risk category, ranging "
            "from annual checks in low-risk patients to multiple times per year in very-high-risk "
            "patients. Trends over time are generally more informative than a single value."
        ),
    },
    {
        "id": "egfr-equation",
        "title": "Interpreting eGFR estimates",
        "source": "KDIGO 2024 CKD Guideline (paraphrase)",
        "url": "https://kdigo.org/guidelines/ckd-evaluation-and-management/",
        "tags": ["egfr", "creatinine", "equation", "ckd-epi"],
        "text": (
            "eGFR is estimated from serum creatinine (commonly the CKD-EPI 2021 equation) along "
            "with age and sex. Estimates are less reliable in extremes of muscle mass, acute "
            "illness, and unstable creatinine, so clinical context should be considered."
        ),
    },
    {
        "id": "bp-targets",
        "title": "Blood pressure in CKD",
        "source": "KDIGO 2024 CKD Guideline (paraphrase)",
        "url": "https://kdigo.org/guidelines/ckd-evaluation-and-management/",
        "tags": ["blood pressure", "hypertension", "bp", "cardiovascular"],
        "text": (
            "Blood pressure control is a central part of CKD care and reduces cardiovascular and "
            "kidney risk. A systolic target of less than 120 mmHg is suggested for many adults "
            "with CKD when tolerated, individualized to the patient."
        ),
    },
    {
        "id": "ras-inhibitors",
        "title": "RAS inhibitors and albuminuria",
        "source": "KDIGO 2024 CKD Guideline (paraphrase)",
        "url": "https://kdigo.org/guidelines/ckd-evaluation-and-management/",
        "tags": ["ace inhibitor", "arb", "ras", "albuminuria", "proteinuria", "medication"],
        "text": (
            "Angiotensin-converting enzyme inhibitors or angiotensin receptor blockers are "
            "recommended for patients with CKD and albuminuria, with follow-up of creatinine and "
            "potassium after initiation. Any such decision and dosing is made by a clinician."
        ),
    },
    {
        "id": "sglt2-inhibitors",
        "title": "SGLT2 inhibitors in CKD",
        "source": "KDIGO 2024 CKD Guideline (paraphrase)",
        "url": "https://kdigo.org/guidelines/ckd-evaluation-and-management/",
        "tags": ["sglt2", "medication", "progression", "diabetes"],
        "text": (
            "SGLT2 inhibitors are recommended for many adults with CKD to slow progression and "
            "reduce cardiovascular risk, independent of diabetes status in eligible patients. "
            "Eligibility and prescribing remain clinician decisions."
        ),
    },
    {
        "id": "hyperkalemia",
        "title": "Potassium and hyperkalemia",
        "source": "KDIGO 2024 CKD Guideline (paraphrase)",
        "url": "https://kdigo.org/guidelines/ckd-evaluation-and-management/",
        "tags": ["potassium", "hyperkalemia", "safety", "urgent"],
        "text": (
            "Hyperkalemia is more common as kidney function declines and can be aggravated by some "
            "medications. Markedly elevated potassium is a potentially urgent finding that should "
            "be confirmed and reviewed promptly by a clinician."
        ),
    },
    {
        "id": "acidosis",
        "title": "Metabolic acidosis in CKD",
        "source": "KDIGO 2024 CKD Guideline (paraphrase)",
        "url": "https://kdigo.org/guidelines/ckd-evaluation-and-management/",
        "tags": ["bicarbonate", "acidosis", "safety"],
        "text": (
            "Low serum bicarbonate suggests metabolic acidosis, which can occur with more advanced "
            "CKD. It should be interpreted with the clinical picture and reviewed by a clinician."
        ),
    },
    {
        "id": "medication-caution",
        "title": "Kidney-relevant medication cautions",
        "source": "NIDDK / KDIGO (paraphrase)",
        "url": "https://www.niddk.nih.gov/health-information/kidney-disease",
        "tags": ["medication", "nsaid", "safety", "nephrotoxic"],
        "text": (
            "Some medications, such as nonsteroidal anti-inflammatory drugs, can affect kidney "
            "function and may warrant caution in CKD. Reviewing the full medication list for "
            "kidney-related concerns is a clinician or pharmacist responsibility."
        ),
    },
    {
        "id": "referral",
        "title": "When to refer to nephrology",
        "source": "KDIGO 2024 CKD Guideline (paraphrase)",
        "url": "https://kdigo.org/guidelines/ckd-evaluation-and-management/",
        "tags": ["referral", "nephrology", "egfr", "risk"],
        "text": (
            "Referral to nephrology is generally considered for more advanced or rapidly "
            "progressing CKD, significant albuminuria, and difficult-to-manage complications. "
            "The decision is individualized by the treating clinician."
        ),
    },
]


def all_documents() -> list[dict]:
    return GUIDELINES
