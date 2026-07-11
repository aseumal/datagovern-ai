"""
DataGovern AI — FastAPI backend entrypoint.

Phase 1 + 1.5 scope:
- CSV upload endpoint with validation (delimiter/encoding/structure)
- Dataset preview (first N rows)
- In-memory dataset store keyed by dataset_id (no DB yet — SQLite comes later)

Agents (profiler, PII, policy, risk, recommendation, report) are added in
later phases and will read from the same in-memory store via dataset_id.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from langgraph.types import Command
from pydantic import BaseModel

from app.agents.governance_graph import build_governance_graph, initial_state
from app.agents.pii_detector import detect_pii
from app.agents.pii_recheck import recheck_low_confidence_findings
from app.agents.policy_matcher import check_policy_compliance
from app.agents.profiler import profile_dataset
from app.agents.recommendation_agent import generate_recommendations
from app.agents.report_generator import generate_report
from app.agents.risk_scorer import compute_risk_score
from app.services.csv_service import build_preview, validate_and_parse_csv

app = FastAPI(
    title="DataGovern AI",
    description="Agentic data governance and data quality review platform.",
    version="0.1.0",
)

# Allow the local Vite dev server (and any other origin during development)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory store: dataset_id -> {"filename": str, "dataframe": pd.DataFrame, "validation": dict}
# Replace with SQLite/PostgreSQL-backed storage in a later phase.
DATASET_STORE: dict[str, dict] = {}


SAMPLE_DATASETS = [
    {
        "filename": "customer_dataset_with_issues.csv",
        "label": "Customer records — duplicate IDs, missing values, invalid formats (synthetic)",
    },
    {
        "filename": "insurance.csv",
        "label": "Insurance — medical insurance cost records (age, BMI, smoker status, region)",
    },
    {
        "filename": "loan_applications.csv",
        "label": "Finance — loan applications (income, credit history, loan amount)",
    },
    {
        "filename": "enterprise_retail_orders.csv",
        "label": "Enterprise retail — large-client order & financial records (customer names, sales, profit)",
    },
]


def _seed_sample_dataset(filename: str, label: str) -> None:
    """Preload one fully-processed sample dataset so "Previous uploads" isn't
    empty on a fresh backend start -- lets a visitor check every agent's
    output with a single click instead of uploading and running all six
    steps by hand. Never blocks server startup if anything goes wrong."""
    sample_path = Path(__file__).resolve().parent.parent.parent / "sample_data" / filename
    try:
        raw_bytes = sample_path.read_bytes()
        result = validate_and_parse_csv(raw_bytes, sample_path.name)
        if not result.is_valid:
            return

        dataset_id = str(uuid.uuid4())
        entry = {
            "filename": sample_path.name,
            "dataframe": result.dataframe,
            "validation": result.to_public_dict(),
            "uploaded_at": datetime.now(timezone.utc).isoformat(),
            "is_sample": True,
            "sample_label": label,
        }
        DATASET_STORE[dataset_id] = entry

        entry["profiling"] = profile_dataset(entry["dataframe"])
        entry["pii"] = detect_pii(entry["dataframe"])
        columns = list(entry["dataframe"].columns.astype(str))
        entry["policy_check"] = check_policy_compliance(columns, entry["pii"]["findings"])
        entry["risk"] = compute_risk_score(
            entry["pii"]["findings"], entry["policy_check"]["evaluations"], entry["profiling"]
        )
        entry["recommendations"] = generate_recommendations(
            entry["profiling"], entry["pii"]["findings"], entry["policy_check"]["evaluations"], entry["risk"]
        )
        entry["report"] = generate_report(
            dataset_id,
            entry["filename"],
            entry["profiling"],
            entry["pii"],
            entry["policy_check"],
            entry["risk"],
            entry["recommendations"],
        )
    except Exception as exc:  # noqa: BLE001 -- seeding is a nice-to-have, never block server startup
        print(f"Warning: could not seed sample dataset '{filename}': {exc}")


for _sample in SAMPLE_DATASETS:
    _seed_sample_dataset(_sample["filename"], _sample["label"])

# Phase 8: the LangGraph-orchestrated pipeline. Built once against the same
# in-memory store so its nodes can look up each dataset's dataframe.
GOVERNANCE_GRAPH = build_governance_graph(DATASET_STORE)


class ReviewDecision(BaseModel):
    decision: Literal["approved", "rejected"]


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.post("/datasets/upload")
async def upload_dataset(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only .csv files are supported right now.")

    raw_bytes = await file.read()
    result = validate_and_parse_csv(raw_bytes, file.filename)

    if not result.is_valid:
        raise HTTPException(status_code=400, detail=result.error)

    dataset_id = str(uuid.uuid4())
    DATASET_STORE[dataset_id] = {
        "filename": file.filename,
        "dataframe": result.dataframe,
        "validation": result.to_public_dict(),
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
    }

    preview = build_preview(result.dataframe)

    return {
        "dataset_id": dataset_id,
        "filename": file.filename,
        "validation": result.to_public_dict(),
        "preview": preview,
    }


def _dataset_status(entry: dict) -> dict:
    """A snapshot of what's been run on a dataset and its headline results so
    far -- reuses whatever's already cached, no separate event log."""
    profiling = entry.get("profiling")
    pii = entry.get("pii")
    policy_check = entry.get("policy_check")
    risk = entry.get("risk")

    return {
        "steps_completed": [
            step
            for step, key in (
                ("profile", "profiling"),
                ("pii", "pii"),
                ("policy", "policy_check"),
                ("risk", "risk"),
                ("recommendations", "recommendations"),
                ("report", "report"),
            )
            if key in entry
        ],
        "validation_warnings_count": len(entry["validation"]["warnings"]),
        "quality_score": profiling["quality_score"] if profiling else None,
        "quality_level": profiling["quality_level"] if profiling else None,
        "pii_flagged": pii["columns_flagged"] if pii else None,
        "highest_pii_sensitivity": pii["highest_sensitivity"] if pii else None,
        "policy_violated_count": policy_check["violated_count"] if policy_check else None,
        "risk_level": risk["risk_level"] if risk else None,
        "governance_decision": risk["governance_decision"] if risk else None,
    }


@app.get("/datasets")
def list_datasets():
    """Datasets uploaded during this backend process's lifetime -- in-memory
    only, same as the rest of the store (no DB yet). Most recent first."""
    datasets = [
        {
            "dataset_id": dataset_id,
            "filename": entry["filename"],
            "uploaded_at": entry["uploaded_at"],
            "row_count": int(entry["dataframe"].shape[0]),
            "column_count": int(entry["dataframe"].shape[1]),
            "is_sample": entry.get("is_sample", False),
            "sample_label": entry.get("sample_label"),
            "status": _dataset_status(entry),
        }
        for dataset_id, entry in DATASET_STORE.items()
    ]
    datasets.sort(key=lambda d: d["uploaded_at"], reverse=True)
    return {"datasets": datasets}


@app.get("/datasets/{dataset_id}/full")
def get_dataset_full(dataset_id: str):
    """Everything currently cached for a dataset, so the frontend can fully
    restore its view when a user picks a previously uploaded dataset instead
    of uploading a new one. Report is summarized (no html_report -- that's
    served separately by /report/download)."""
    entry = DATASET_STORE.get(dataset_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Dataset not found. It may have expired or was never uploaded.")

    report = entry.get("report")
    report_summary = (
        {
            "generated_at": report["generated_at"],
            "executive_summary": report["executive_summary"],
            "llm_status": report["llm_status"],
        }
        if report
        else None
    )

    return {
        "dataset_id": dataset_id,
        "filename": entry["filename"],
        "uploaded_at": entry["uploaded_at"],
        "validation": entry["validation"],
        "preview": build_preview(entry["dataframe"]),
        "profiling": entry.get("profiling"),
        "pii": entry.get("pii"),
        "policy_check": entry.get("policy_check"),
        "risk": entry.get("risk"),
        "recommendations": entry.get("recommendations"),
        "report": report_summary,
    }


@app.get("/datasets/{dataset_id}/preview")
def get_dataset_preview(dataset_id: str, rows: int = 10):
    entry = DATASET_STORE.get(dataset_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Dataset not found. It may have expired or was never uploaded.")

    preview = build_preview(entry["dataframe"], n_rows=rows)
    return {
        "dataset_id": dataset_id,
        "filename": entry["filename"],
        "validation": entry["validation"],
        "preview": preview,
    }


@app.post("/datasets/{dataset_id}/profile")
def profile_dataset_endpoint(dataset_id: str):
    entry = DATASET_STORE.get(dataset_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Dataset not found. It may have expired or was never uploaded.")

    if "profiling" not in entry:
        entry["profiling"] = profile_dataset(entry["dataframe"])

    return {
        "dataset_id": dataset_id,
        "filename": entry["filename"],
        "profiling": entry["profiling"],
    }


@app.post("/datasets/{dataset_id}/pii-detect")
def detect_pii_endpoint(dataset_id: str):
    entry = DATASET_STORE.get(dataset_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Dataset not found. It may have expired or was never uploaded.")

    if "pii" not in entry:
        entry["pii"] = detect_pii(entry["dataframe"])

    return {
        "dataset_id": dataset_id,
        "filename": entry["filename"],
        "pii": entry["pii"],
    }


@app.post("/datasets/{dataset_id}/pii-recheck")
def recheck_pii_endpoint(dataset_id: str):
    entry = DATASET_STORE.get(dataset_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Dataset not found. It may have expired or was never uploaded.")

    if "pii" not in entry:
        raise HTTPException(
            status_code=404,
            detail="No PII scan found for this dataset. Run /pii-detect before requesting a re-check.",
        )

    entry["pii"] = recheck_low_confidence_findings(entry["pii"])

    return {
        "dataset_id": dataset_id,
        "filename": entry["filename"],
        "pii": entry["pii"],
    }


@app.post("/datasets/{dataset_id}/policy-check")
def policy_check_endpoint(dataset_id: str):
    entry = DATASET_STORE.get(dataset_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Dataset not found. It may have expired or was never uploaded.")

    if "pii" not in entry:
        raise HTTPException(
            status_code=404,
            detail="No PII scan found for this dataset. Run /pii-detect before requesting a policy check.",
        )

    columns = list(entry["dataframe"].columns.astype(str))
    entry["policy_check"] = check_policy_compliance(columns, entry["pii"]["findings"])

    return {
        "dataset_id": dataset_id,
        "filename": entry["filename"],
        "policy_check": entry["policy_check"],
    }


@app.post("/datasets/{dataset_id}/risk-score")
def risk_score_endpoint(dataset_id: str):
    entry = DATASET_STORE.get(dataset_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Dataset not found. It may have expired or was never uploaded.")

    missing_steps = [
        step
        for step, key in (("profiler", "profiling"), ("PII detection", "pii"), ("policy check", "policy_check"))
        if key not in entry
    ]
    if missing_steps:
        raise HTTPException(
            status_code=404,
            detail=f"Run the following before risk scoring: {', '.join(missing_steps)}.",
        )

    entry["risk"] = compute_risk_score(
        entry["pii"]["findings"],
        entry["policy_check"]["evaluations"],
        entry["profiling"],
    )

    return {
        "dataset_id": dataset_id,
        "filename": entry["filename"],
        "risk": entry["risk"],
    }


@app.post("/datasets/{dataset_id}/recommendations")
def recommendations_endpoint(dataset_id: str):
    entry = DATASET_STORE.get(dataset_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Dataset not found. It may have expired or was never uploaded.")

    missing_steps = [
        step
        for step, key in (
            ("profiler", "profiling"),
            ("PII detection", "pii"),
            ("policy check", "policy_check"),
            ("risk scoring", "risk"),
        )
        if key not in entry
    ]
    if missing_steps:
        raise HTTPException(
            status_code=404,
            detail=f"Run the following before generating recommendations: {', '.join(missing_steps)}.",
        )

    entry["recommendations"] = generate_recommendations(
        entry["profiling"],
        entry["pii"]["findings"],
        entry["policy_check"]["evaluations"],
        entry["risk"],
    )

    return {
        "dataset_id": dataset_id,
        "filename": entry["filename"],
        "recommendations": entry["recommendations"],
    }


@app.post("/datasets/{dataset_id}/report")
def generate_report_endpoint(dataset_id: str):
    entry = DATASET_STORE.get(dataset_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Dataset not found. It may have expired or was never uploaded.")

    missing_steps = [
        step
        for step, key in (
            ("profiler", "profiling"),
            ("PII detection", "pii"),
            ("policy check", "policy_check"),
            ("risk scoring", "risk"),
            ("recommendations", "recommendations"),
        )
        if key not in entry
    ]
    if missing_steps:
        raise HTTPException(
            status_code=404,
            detail=f"Run the following before generating a report: {', '.join(missing_steps)}.",
        )

    entry["report"] = generate_report(
        dataset_id,
        entry["filename"],
        entry["profiling"],
        entry["pii"],
        entry["policy_check"],
        entry["risk"],
        entry["recommendations"],
    )

    return {
        "dataset_id": dataset_id,
        "filename": entry["filename"],
        "report": {
            "generated_at": entry["report"]["generated_at"],
            "executive_summary": entry["report"]["executive_summary"],
            "llm_status": entry["report"]["llm_status"],
        },
    }


@app.get("/datasets/{dataset_id}/report/download")
def download_report_endpoint(dataset_id: str):
    entry = DATASET_STORE.get(dataset_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Dataset not found. It may have expired or was never uploaded.")

    if "report" not in entry:
        raise HTTPException(
            status_code=404,
            detail="No report generated yet for this dataset. Run /report before downloading.",
        )

    return HTMLResponse(
        content=entry["report"]["html_report"],
        headers={"Content-Disposition": f'attachment; filename="governance-report-{dataset_id[:8]}.html"'},
    )


def _pipeline_config(dataset_id: str) -> dict:
    return {"configurable": {"thread_id": dataset_id}}


def _sync_pipeline_result(entry: dict, result: dict) -> None:
    """Mirror the graph's state into the same DATASET_STORE keys the manual,
    per-agent endpoints use, so every existing UI component can render a
    pipeline-produced result exactly like a manually-triggered one."""
    for state_key, entry_key in (
        ("profiling_results", "profiling"),
        ("pii", "pii"),
        ("policy_check", "policy_check"),
        ("risk", "risk"),
        ("recommendations", "recommendations"),
        ("report", "report"),
    ):
        value = result.get(state_key)
        if value:
            entry[entry_key] = value


def _build_pipeline_response(dataset_id: str, entry: dict, result: dict) -> dict:
    _sync_pipeline_result(entry, result)

    interrupts = result.get("__interrupt__")
    pending_review = bool(interrupts)

    response = {
        "dataset_id": dataset_id,
        "filename": entry["filename"],
        "pending_review": pending_review,
        "profiling": entry.get("profiling"),
        "pii": entry.get("pii"),
        "policy_check": entry.get("policy_check"),
        "risk": entry.get("risk"),
        "recommendations": entry.get("recommendations"),
        "report": None,
        "review_request": None,
    }

    if pending_review:
        response["review_request"] = interrupts[0].value
    elif entry.get("report"):
        report = entry["report"]
        response["report"] = {
            "generated_at": report["generated_at"],
            "executive_summary": report["executive_summary"],
            "llm_status": report["llm_status"],
        }

    return response


@app.post("/datasets/{dataset_id}/pipeline/run")
def run_pipeline_endpoint(dataset_id: str):
    entry = DATASET_STORE.get(dataset_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Dataset not found. It may have expired or was never uploaded.")

    config = _pipeline_config(dataset_id)
    result = GOVERNANCE_GRAPH.invoke(initial_state(dataset_id, entry["filename"]), config)
    return _build_pipeline_response(dataset_id, entry, result)


@app.post("/datasets/{dataset_id}/pipeline/review")
def review_pipeline_endpoint(dataset_id: str, review: ReviewDecision):
    entry = DATASET_STORE.get(dataset_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="Dataset not found. It may have expired or was never uploaded.")

    config = _pipeline_config(dataset_id)
    state_snapshot = GOVERNANCE_GRAPH.get_state(config)
    if not state_snapshot.next:
        raise HTTPException(status_code=400, detail="No pending review for this dataset.")

    result = GOVERNANCE_GRAPH.invoke(Command(resume=review.decision), config)
    return _build_pipeline_response(dataset_id, entry, result)
