"""
LLM PII Confidence Re-check Agent.

Phase 3b: for PII findings the rule-based detector flagged as low-confidence
(needs_review=True), ask an LLM for a second opinion using only the
already-masked examples -- never raw values, keeping the same privacy
posture as the rest of the PII agent. Falls back to the rule-based result
untouched if the LLM call fails for any reason (missing/invalid API key,
rate limit, network error, malformed output), per the revised design doc's
safety-net philosophy: the rule-based guess is always the floor, the LLM
call only refines it when it succeeds.
"""

from __future__ import annotations

import json

import anthropic

RECHECK_MODEL = "claude-haiku-4-5"

SENSITIVITY_RANK = {"Restricted": 2, "Confidential": 1, "Public": 0}

CLASSIFICATION_SCHEMA = {
    "type": "object",
    "properties": {
        "classifications": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "column": {"type": "string"},
                    "is_pii": {"type": "boolean"},
                    "pii_type": {"type": "string"},
                    "sensitivity_level": {
                        "type": "string",
                        "enum": ["Restricted", "Confidential", "Public"],
                    },
                    "confidence": {"type": "number"},
                    "reasoning": {"type": "string"},
                },
                "required": [
                    "column",
                    "is_pii",
                    "pii_type",
                    "sensitivity_level",
                    "confidence",
                    "reasoning",
                ],
                "additionalProperties": False,
            },
        }
    },
    "required": ["classifications"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = (
    "You are a data governance assistant classifying ambiguous columns in a "
    "customer dataset. You will be given columns with a rule-based guess and a "
    "few masked example values (e.g. 'CU*****01' -- middle characters are "
    "redacted; only length and a couple of edge characters are visible). For "
    "each column, decide whether it actually contains personally identifiable "
    "information (PII), and if so how sensitive it is, judging only from the "
    "column name and the shape of the masked examples. "
    "'Restricted' means directly identifying and highly sensitive (national ID, "
    "passport, credit card, health data). 'Confidential' means personal but "
    "lower risk (name, email, phone, address, date of birth). 'Public' means "
    "not personally identifying (an internal sequential ID, a region code, a "
    "product SKU) -- use this with is_pii=false."
)


def _build_user_message(findings_to_recheck: list[dict]) -> str:
    columns_payload = [
        {
            "column": f["column"],
            "rule_based_guess": f["pii_type"],
            "masked_examples": f["examples"],
        }
        for f in findings_to_recheck
    ]
    return f"Classify each of these columns:\n\n{json.dumps(columns_payload, indent=2)}"


def _highest_sensitivity(findings: list[dict]) -> str | None:
    highest = None
    for finding in findings:
        level = finding["sensitivity_level"]
        if highest is None or SENSITIVITY_RANK[level] > SENSITIVITY_RANK[highest]:
            highest = level
    return highest


def _unchanged_result(pii: dict, reason: str, error: str | None = None) -> dict:
    return {
        **pii,
        "cleared_by_llm": pii.get("cleared_by_llm", []),
        "llm_recheck": {"performed": False, "reason": reason, "error": error},
    }


def recheck_low_confidence_findings(pii: dict) -> dict:
    findings = pii["findings"]
    needs_review = [f for f in findings if f["needs_review"]]

    if not needs_review:
        return _unchanged_result(pii, reason="no_low_confidence_findings")

    try:
        client = anthropic.Anthropic()
        response = client.messages.create(
            model=RECHECK_MODEL,
            max_tokens=1024,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": _build_user_message(needs_review)}],
            output_config={"format": {"type": "json_schema", "schema": CLASSIFICATION_SCHEMA}},
        )
        text_block = next((block for block in response.content if block.type == "text"), None)
        if text_block is None:
            raise ValueError("No text content in LLM response")
        classifications = json.loads(text_block.text)["classifications"]
    except Exception as exc:  # noqa: BLE001 -- any failure falls back to rule-based results
        return _unchanged_result(pii, reason="llm_call_failed", error=str(exc))

    classifications_by_column = {c["column"]: c for c in classifications}

    updated_findings = []
    cleared_by_llm = list(pii.get("cleared_by_llm", []))

    for finding in findings:
        classification = classifications_by_column.get(finding["column"])
        if classification is None or not finding["needs_review"]:
            updated_findings.append(finding)
            continue

        if not classification["is_pii"]:
            cleared_by_llm.append(
                {
                    "column": finding["column"],
                    "original_pii_type": finding["pii_type"],
                    "llm_reasoning": classification["reasoning"],
                }
            )
            continue

        updated_findings.append(
            {
                **finding,
                "pii_type": classification["pii_type"],
                "sensitivity_level": classification["sensitivity_level"],
                "confidence": classification["confidence"],
                "needs_review": False,
                "detection_basis": "llm_recheck",
                "llm_reasoning": classification["reasoning"],
            }
        )

    return {
        "findings": updated_findings,
        "columns_flagged": len(updated_findings),
        "highest_sensitivity": _highest_sensitivity(updated_findings),
        "needs_review_count": sum(1 for f in updated_findings if f["needs_review"]),
        "cleared_by_llm": cleared_by_llm,
        "llm_recheck": {"performed": True, "reason": None, "error": None},
    }
