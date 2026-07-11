"""
PII Detection Agent.

Phase 3 scope: rule-based PII detection using column-name heuristics and
regex pattern matching against sample values. This is deliberately NOT
NER/Presidio-based -- that's a stated future enhancement.

Findings below 0.7 confidence are marked needs_review: true. An LLM-based
confidence re-check for those ambiguous fields (per the revised design doc)
is a later phase -- this agent only produces the findings that re-check
would consume.
"""

from __future__ import annotations

import re

import pandas as pd

from app.agents.profiler import ID_COLUMN_NAME_PATTERN, _non_null_values

MAX_EXAMPLES = 3
LOW_CONFIDENCE_THRESHOLD = 0.7

EMAIL_VALUE_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_VALUE_PATTERN = re.compile(r"^\+?[\d\-\s()]{7,}$")
CREDIT_CARD_VALUE_PATTERN = re.compile(r"^\d{13,19}$")
IP_ADDRESS_VALUE_PATTERN = re.compile(r"^(\d{1,3}\.){3}\d{1,3}$")

# Ordered rules: first matching name_pattern wins. Each rule optionally
# validates sample values with value_pattern to raise/lower confidence.
PII_RULES = [
    {
        "pii_type": "email",
        "name_pattern": re.compile(r"email", re.IGNORECASE),
        "value_pattern": EMAIL_VALUE_PATTERN,
        "sensitivity_level": "Confidential",
    },
    {
        "pii_type": "phone_number",
        "name_pattern": re.compile(r"phone|mobile|contact_no|contact_number", re.IGNORECASE),
        "value_pattern": PHONE_VALUE_PATTERN,
        "sensitivity_level": "Confidential",
    },
    {
        "pii_type": "national_id",
        "name_pattern": re.compile(r"ssn|social_security|national_id|passport|\btin\b", re.IGNORECASE),
        "value_pattern": None,
        "sensitivity_level": "Restricted",
    },
    {
        "pii_type": "credit_card",
        "name_pattern": re.compile(r"credit_card|card_number|card_no|cc_num", re.IGNORECASE),
        "value_pattern": CREDIT_CARD_VALUE_PATTERN,
        "sensitivity_level": "Restricted",
    },
    {
        "pii_type": "date_of_birth",
        "name_pattern": re.compile(r"\bdob\b|date_of_birth|birth_date|birthdate", re.IGNORECASE),
        "value_pattern": None,
        "sensitivity_level": "Confidential",
    },
    {
        "pii_type": "physical_address",
        "name_pattern": re.compile(r"address|street_address|home_address|postal_code|zip_code", re.IGNORECASE),
        "value_pattern": None,
        "sensitivity_level": "Confidential",
    },
    {
        "pii_type": "full_name",
        "name_pattern": re.compile(r"^name$|full_name|first_name|last_name|surname", re.IGNORECASE),
        "value_pattern": None,
        "sensitivity_level": "Confidential",
    },
    {
        "pii_type": "ip_address",
        "name_pattern": re.compile(r"ip_address|ip_addr|^ip$", re.IGNORECASE),
        "value_pattern": IP_ADDRESS_VALUE_PATTERN,
        "sensitivity_level": "Confidential",
    },
]


def _mask(value: str) -> str:
    """Redacts a sample value for display, keeping just enough to recognize the shape."""
    value = str(value)
    if len(value) <= 4:
        return "*" * len(value)
    return f"{value[:2]}{'*' * (len(value) - 4)}{value[-2:]}"


def _score_named_match(non_null: pd.Series, value_pattern: re.Pattern | None) -> tuple[float, str]:
    if value_pattern is None:
        return 0.65, "column_name_only"

    if len(non_null) == 0:
        return 0.5, "column_name_only"

    match_rate = non_null.str.match(value_pattern).mean()
    if match_rate >= 0.8:
        return 0.95, "column_name_and_value_pattern"
    return 0.4, "column_name_value_mismatch"


def _detect_named_pii(df: pd.DataFrame) -> tuple[list[dict], set[str]]:
    findings = []
    matched_columns: set[str] = set()

    for column_name in df.columns:
        for rule in PII_RULES:
            if not rule["name_pattern"].search(column_name):
                continue

            non_null = _non_null_values(df[column_name])
            confidence, basis = _score_named_match(non_null, rule["value_pattern"])

            findings.append(
                {
                    "column": column_name,
                    "pii_type": rule["pii_type"],
                    "sensitivity_level": rule["sensitivity_level"],
                    "confidence": confidence,
                    "needs_review": confidence < LOW_CONFIDENCE_THRESHOLD,
                    "detection_basis": basis,
                    "examples": [_mask(v) for v in non_null.head(MAX_EXAMPLES).tolist()],
                }
            )
            matched_columns.add(column_name)
            break  # first matching rule wins, don't double-count a column

    return findings, matched_columns


def _detect_ambiguous_id_columns(df: pd.DataFrame, already_matched: set[str]) -> list[dict]:
    """
    Columns that look like IDs/codes/refs by name but weren't caught by a specific
    PII rule above. These could be internal keys, or could be a national ID/account
    number mislabeled -- flag them cautiously at low confidence rather than silently
    skipping, per the revised design doc's PII re-check example (e.g. `id_2`, `ref_code`).
    """
    findings = []
    for column_name in df.columns:
        if column_name in already_matched:
            continue
        if not ID_COLUMN_NAME_PATTERN.search(column_name):
            continue

        non_null = _non_null_values(df[column_name])
        findings.append(
            {
                "column": column_name,
                "pii_type": "unknown_id_or_code",
                "sensitivity_level": "Restricted",
                "confidence": 0.35,
                "needs_review": True,
                "detection_basis": "ambiguous_column_name",
                "examples": [_mask(v) for v in non_null.head(MAX_EXAMPLES).tolist()],
            }
        )
    return findings


def detect_pii(df: pd.DataFrame) -> dict:
    named_findings, matched_columns = _detect_named_pii(df)
    ambiguous_findings = _detect_ambiguous_id_columns(df, matched_columns)
    findings = named_findings + ambiguous_findings

    sensitivity_rank = {"Restricted": 2, "Confidential": 1}
    highest_sensitivity = None
    for finding in findings:
        level = finding["sensitivity_level"]
        if highest_sensitivity is None or sensitivity_rank[level] > sensitivity_rank[highest_sensitivity]:
            highest_sensitivity = level

    return {
        "findings": findings,
        "columns_flagged": len(findings),
        "highest_sensitivity": highest_sensitivity,
        "needs_review_count": sum(1 for f in findings if f["needs_review"]),
    }
