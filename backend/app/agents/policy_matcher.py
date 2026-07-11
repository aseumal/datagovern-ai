"""
Governance Policy Matching Agent.

Phase 4: match a dataset's columns and PII findings against free-text
governance policy statements. Unlike a column-name lookup against a
hardcoded JSON list, this asks an LLM to reason about which columns a
policy applies to and why, given only the policy's rule_text plus a
summary of PII findings -- never raw data.

Falls back to a keyword-based check as a sanity floor if the LLM call
fails or returns malformed output, per the revised design doc.
"""

from __future__ import annotations

import json
from pathlib import Path

import anthropic

POLICY_MATCH_MODEL = "claude-haiku-4-5"

SEVERITY_RANK = {"High": 2, "Medium": 1, "Low": 0}

DEFAULT_POLICIES_PATH = Path(__file__).resolve().parent.parent / "policies" / "default_policies.json"

EVALUATION_SCHEMA = {
    "type": "object",
    "properties": {
        "policy_evaluations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "policy_id": {"type": "string"},
                    "violated": {"type": "boolean"},
                    "applicable_columns": {"type": "array", "items": {"type": "string"}},
                    "evidence": {"type": "string"},
                },
                "required": ["policy_id", "violated", "applicable_columns", "evidence"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["policy_evaluations"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = (
    "You are a data governance assistant. You will be given a list of free-text "
    "governance policies, a dataset's column names, and a summary of PII findings "
    "already detected in that dataset (column, pii_type, sensitivity_level). For "
    "each policy, decide which columns it applies to and whether the dataset "
    "violates it, based only on the rule text and the information given -- you "
    "cannot see the actual data values. Provide brief evidence for your reasoning."
)


def load_default_policies() -> list[dict]:
    return json.loads(DEFAULT_POLICIES_PATH.read_text())


def _build_user_message(columns: list[str], pii_findings: list[dict], policies: list[dict]) -> str:
    pii_summary = [
        {"column": f["column"], "pii_type": f["pii_type"], "sensitivity_level": f["sensitivity_level"]}
        for f in pii_findings
    ]
    payload = {
        "dataset_columns": columns,
        "pii_findings": pii_summary,
        "policies": [
            {"policy_id": p["policy_id"], "policy_name": p["policy_name"], "rule_text": p["rule_text"]}
            for p in policies
        ],
    }
    return f"Evaluate this dataset against each policy:\n\n{json.dumps(payload, indent=2)}"


def _keyword_fallback(columns: list[str], pii_findings: list[dict], policies: list[dict]) -> list[dict]:
    sensitive_columns = [
        f["column"] for f in pii_findings if f["sensitivity_level"] in ("Restricted", "Confidential")
    ]
    keyword_matched_terms = ("pii", "personal", "identif", "restricted", "sensitive")

    evaluations = []
    for policy in policies:
        rule_text_lower = policy["rule_text"].lower()
        keyword_hit = any(term in rule_text_lower for term in keyword_matched_terms)

        if keyword_hit and sensitive_columns:
            evaluations.append(
                {
                    "policy_id": policy["policy_id"],
                    "violated": True,
                    "applicable_columns": sensitive_columns,
                    "evidence": (
                        f"Fallback keyword check: policy text references personal/sensitive data and "
                        f"{len(sensitive_columns)} PII column(s) were found."
                    ),
                }
            )
        else:
            evaluations.append(
                {
                    "policy_id": policy["policy_id"],
                    "violated": False,
                    "applicable_columns": [],
                    "evidence": "Fallback keyword check: no keyword match, or no PII findings present.",
                }
            )
    return evaluations


def _merge_evaluations(evaluations: list[dict], policies: list[dict], detection_basis: str) -> list[dict]:
    policies_by_id = {p["policy_id"]: p for p in policies}
    merged = []
    for evaluation in evaluations:
        policy = policies_by_id.get(evaluation["policy_id"])
        if policy is None:
            continue
        merged.append(
            {
                "policy_id": policy["policy_id"],
                "policy_name": policy["policy_name"],
                "severity": policy["severity"],
                "violated": evaluation["violated"],
                "applicable_columns": evaluation["applicable_columns"],
                "evidence": evaluation["evidence"],
                "detection_basis": detection_basis,
            }
        )
    return merged


def _highest_severity(evaluations: list[dict]) -> str | None:
    violated = [e for e in evaluations if e["violated"]]
    if not violated:
        return None
    highest = None
    for evaluation in violated:
        level = evaluation["severity"]
        if highest is None or SEVERITY_RANK[level] > SEVERITY_RANK[highest]:
            highest = level
    return highest


def check_policy_compliance(columns: list[str], pii_findings: list[dict], policies: list[dict] | None = None) -> dict:
    policies = policies if policies is not None else load_default_policies()

    try:
        client = anthropic.Anthropic()
        response = client.messages.create(
            model=POLICY_MATCH_MODEL,
            max_tokens=2048,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": _build_user_message(columns, pii_findings, policies)}],
            output_config={"format": {"type": "json_schema", "schema": EVALUATION_SCHEMA}},
        )
        text_block = next((block for block in response.content if block.type == "text"), None)
        if text_block is None:
            raise ValueError("No text content in LLM response")
        raw_evaluations = json.loads(text_block.text)["policy_evaluations"]
        evaluations = _merge_evaluations(raw_evaluations, policies, detection_basis="llm_reasoning")
        performed = True
        reason = None
        error = None
    except Exception as exc:  # noqa: BLE001 -- any failure falls back to keyword-based check
        raw_evaluations = _keyword_fallback(columns, pii_findings, policies)
        evaluations = _merge_evaluations(raw_evaluations, policies, detection_basis="keyword_fallback")
        performed = False
        reason = "llm_call_failed"
        error = str(exc)

    return {
        "evaluations": evaluations,
        "violated_count": sum(1 for e in evaluations if e["violated"]),
        "highest_severity": _highest_severity(evaluations),
        "llm_status": {"performed": performed, "reason": reason, "error": error},
    }
