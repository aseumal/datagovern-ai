"""
Recommendation Agent.

Phase 6: synthesize the profiler, PII, policy, and risk-scoring outputs into
a prioritized, actionable remediation list for a data steward -- "here's
what to fix before this dataset can be approved," not just a pile of raw
findings. Uses claude-haiku-4-5, consistent with the model chosen for the
PII re-check and policy-matching agents in this project.

Falls back to a rule-based recommendation list (one recommendation per
already-flagged issue) if the LLM call fails, same safety-net pattern as
the other agents.
"""

from __future__ import annotations

import json

import anthropic

RECOMMENDATION_MODEL = "claude-haiku-4-5"

PRIORITY_RANK = {"High": 2, "Medium": 1, "Low": 0}

RECOMMENDATION_SCHEMA = {
    "type": "object",
    "properties": {
        "recommendations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "priority": {"type": "string", "enum": ["High", "Medium", "Low"]},
                    "title": {"type": "string"},
                    "description": {"type": "string"},
                    "related_columns": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["priority", "title", "description", "related_columns"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["recommendations"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = (
    "You are a data governance assistant writing remediation recommendations for a "
    "data steward. You will be given a summary of a dataset's quality profile, PII "
    "findings, governance policy violations, and an overall risk assessment. Write a "
    "short, prioritized list of concrete, actionable recommendations for what to fix "
    "before this dataset can be approved. Be specific about which columns are "
    "affected and what action to take (e.g. mask a field, deduplicate an ID column, "
    "fix a format, restrict access). Do not restate the findings verbatim -- turn "
    "them into next steps."
)


def _build_user_message(profiling_results: dict, pii_findings: list[dict], policy_evaluations: list[dict], risk: dict) -> str:
    payload = {
        "data_quality": {
            "quality_score": profiling_results["quality_score"],
            "quality_level": profiling_results["quality_level"],
            "duplicate_values_in_id_columns": profiling_results["duplicate_values_in_id_columns"],
            "invalid_email_columns": [c["column"] for c in profiling_results["invalid_email_columns"]],
            "invalid_date_columns": [c["column"] for c in profiling_results["invalid_date_columns"]],
            "high_missing_columns": [
                c for c, pct in profiling_results["missing_percentage_by_column"].items() if pct > 5
            ],
        },
        "pii_findings": [
            {"column": f["column"], "pii_type": f["pii_type"], "sensitivity_level": f["sensitivity_level"]}
            for f in pii_findings
        ],
        "policy_violations": [
            {"policy_name": e["policy_name"], "severity": e["severity"], "columns": e["applicable_columns"]}
            for e in policy_evaluations
            if e["violated"]
        ],
        "risk_assessment": {
            "governance_risk_score": risk["governance_risk_score"],
            "risk_level": risk["risk_level"],
            "governance_decision": risk["governance_decision"],
        },
    }
    return f"Write remediation recommendations for this dataset review:\n\n{json.dumps(payload, indent=2)}"


def _rule_based_fallback(profiling_results: dict, pii_findings: list[dict], policy_evaluations: list[dict]) -> list[dict]:
    recommendations = []

    if profiling_results["duplicate_values_in_id_columns"]:
        dup_columns = [d["column"] for d in profiling_results["duplicate_id_details"]]
        recommendations.append(
            {
                "priority": "High",
                "title": "Deduplicate identifier columns",
                "description": (
                    "One or more ID-like columns contain duplicate values. Investigate and remove or "
                    "merge duplicate records before this dataset can be approved."
                ),
                "related_columns": dup_columns,
            }
        )

    for finding in pii_findings:
        if finding["sensitivity_level"] == "Restricted":
            recommendations.append(
                {
                    "priority": "High",
                    "title": f"Mask or restrict access to '{finding['column']}'",
                    "description": (
                        f"'{finding['column']}' was flagged as Restricted-sensitivity "
                        f"({finding['pii_type']}). Apply masking or access controls before this data "
                        "leaves a controlled environment."
                    ),
                    "related_columns": [finding["column"]],
                }
            )

    invalid_email_cols = [c["column"] for c in profiling_results["invalid_email_columns"]]
    if invalid_email_cols:
        recommendations.append(
            {
                "priority": "Medium",
                "title": "Fix invalid email formats",
                "description": "Some values in email columns do not match a valid email pattern. Correct or remove them.",
                "related_columns": invalid_email_cols,
            }
        )

    invalid_date_cols = [c["column"] for c in profiling_results["invalid_date_columns"]]
    if invalid_date_cols:
        recommendations.append(
            {
                "priority": "Medium",
                "title": "Fix invalid date formats",
                "description": "Some values in date columns could not be parsed. Correct the format or source of these values.",
                "related_columns": invalid_date_cols,
            }
        )

    for evaluation in policy_evaluations:
        if not evaluation["violated"]:
            continue
        recommendations.append(
            {
                "priority": evaluation["severity"],
                "title": f"Address violation of '{evaluation['policy_name']}'",
                "description": evaluation["evidence"],
                "related_columns": evaluation["applicable_columns"],
            }
        )

    return recommendations


def _sort_by_priority(recommendations: list[dict]) -> list[dict]:
    return sorted(recommendations, key=lambda r: PRIORITY_RANK.get(r["priority"], 0), reverse=True)


def generate_recommendations(
    profiling_results: dict, pii_findings: list[dict], policy_evaluations: list[dict], risk: dict
) -> dict:
    try:
        client = anthropic.Anthropic()
        response = client.messages.create(
            model=RECOMMENDATION_MODEL,
            max_tokens=2048,
            system=SYSTEM_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": _build_user_message(profiling_results, pii_findings, policy_evaluations, risk),
                }
            ],
            output_config={"format": {"type": "json_schema", "schema": RECOMMENDATION_SCHEMA}},
        )
        text_block = next((block for block in response.content if block.type == "text"), None)
        if text_block is None:
            raise ValueError("No text content in LLM response")
        recommendations = json.loads(text_block.text)["recommendations"]
        performed = True
        reason = None
        error = None
    except Exception as exc:  # noqa: BLE001 -- any failure falls back to rule-based recommendations
        recommendations = _rule_based_fallback(profiling_results, pii_findings, policy_evaluations)
        performed = False
        reason = "llm_call_failed"
        error = str(exc)

    return {
        "recommendations": _sort_by_priority(recommendations),
        "llm_status": {"performed": performed, "reason": reason, "error": error},
    }
