"""
Risk Scoring Agent.

Phase 5: combine the profiler, PII detection, and policy check outputs into a
single governance risk score. Pure computation, no LLM call -- this is a
deterministic scoring formula, not a judgment call that needs reasoning.

Weighted, capped, category-based scoring (per the revised design doc): flat
point-adding lets issues stack past 100 and makes "High risk" trigger on
almost any real dataset, so each category is scored 0-100 with internal
caps, then combined with fixed weights.
"""

from __future__ import annotations

CATEGORY_WEIGHTS = {"privacy": 0.45, "integrity": 0.35, "compliance": 0.20}

SEVERITY_POINTS = {"High": 20, "Medium": 10, "Low": 5}

RISK_LEVEL_BANDS = [(30, "Low"), (65, "Medium"), (100, "High")]

MISSING_PERCENTAGE_THRESHOLD = 5


def compute_privacy_score(pii_findings: list[dict], policy_violations: list[dict]) -> int:
    score = 0
    restricted_fields = [f for f in pii_findings if f["sensitivity_level"] == "Restricted"]
    confidential_fields = [f for f in pii_findings if f["sensitivity_level"] == "Confidential"]

    score += min(len(restricted_fields) * 20, 60)
    score += min(len(confidential_fields) * 10, 25)

    pii_policy_violations = [v for v in policy_violations if v["violated"] and "PII" in v["policy_name"]]
    score += min(len(pii_policy_violations) * 15, 15)

    return min(score, 100)


def compute_integrity_score(profiling_results: dict) -> int:
    score = 0
    if profiling_results["duplicate_values_in_id_columns"]:
        score += 40

    high_missing_cols = [
        c
        for c, pct in profiling_results["missing_percentage_by_column"].items()
        if pct > MISSING_PERCENTAGE_THRESHOLD
    ]
    score += min(len(high_missing_cols) * 10, 30)

    if profiling_results["invalid_email_columns"]:
        score += min(len(profiling_results["invalid_email_columns"]) * 8, 20)
    if profiling_results["invalid_date_columns"]:
        score += min(len(profiling_results["invalid_date_columns"]) * 8, 10)

    return min(score, 100)


def compute_compliance_score(policy_violations: list[dict]) -> int:
    score = 0
    for violation in policy_violations:
        if not violation["violated"]:
            continue
        score += SEVERITY_POINTS.get(violation["severity"], 5)
    return min(score, 100)


def _risk_level(score: int) -> str:
    for ceiling, level in RISK_LEVEL_BANDS:
        if score <= ceiling:
            return level
    return "High"


def governance_decision(risk_level: str, pii_findings: list[dict], profiling_results: dict) -> tuple[str, bool]:
    """Returns (decision, hard_override_triggered)."""
    # Only a *confirmed* Restricted finding counts here -- the ambiguous-ID-name
    # heuristic in pii_detector labels any unconfirmed ID-like column "Restricted"
    # as a cautious placeholder (needs_review=True) pending the LLM re-check.
    # Treating that guess as certain would auto-reject on a duplicate ID-like
    # column alone, before the re-check ever gets a chance to weigh in --
    # inconsistent with the confidence-gating used everywhere else in this
    # pipeline. Confirmed findings (needs_review=False) are the ones this
    # override is meant to catch.
    restricted_pii = any(
        f["sensitivity_level"] == "Restricted" and not f["needs_review"] for f in pii_findings
    )
    dup_ids = profiling_results["duplicate_values_in_id_columns"]

    # Hard override: severe combination forces rejection regardless of the weighted
    # score -- "we never approve restricted PII + duplicate IDs" is a policy
    # statement, not something that should depend on tuning the weighted formula.
    if restricted_pii and dup_ids:
        return "Rejected Until Remediated", True

    if risk_level == "Low":
        return "Approved", False
    if risk_level == "Medium":
        return "Approved with Conditions", False
    return "Requires Data Steward Review", False


def compute_risk_score(pii_findings: list[dict], policy_violations: list[dict], profiling_results: dict) -> dict:
    privacy_score = compute_privacy_score(pii_findings, policy_violations)
    integrity_score = compute_integrity_score(profiling_results)
    compliance_score = compute_compliance_score(policy_violations)

    governance_risk_score = round(
        privacy_score * CATEGORY_WEIGHTS["privacy"]
        + integrity_score * CATEGORY_WEIGHTS["integrity"]
        + compliance_score * CATEGORY_WEIGHTS["compliance"]
    )
    risk_level = _risk_level(governance_risk_score)
    decision, hard_override_triggered = governance_decision(risk_level, pii_findings, profiling_results)

    return {
        "privacy_score": privacy_score,
        "integrity_score": integrity_score,
        "compliance_score": compliance_score,
        "category_weights": CATEGORY_WEIGHTS,
        "governance_risk_score": governance_risk_score,
        "risk_level": risk_level,
        "governance_decision": decision,
        "hard_override_triggered": hard_override_triggered,
    }
