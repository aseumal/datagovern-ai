from app.agents.risk_scorer import (
    compute_compliance_score,
    compute_integrity_score,
    compute_privacy_score,
    compute_risk_score,
    governance_decision,
)


def test_privacy_score_caps_restricted_contribution():
    # 5 restricted fields would be 5*20=100 uncapped; capped contribution is 60
    findings = [{"sensitivity_level": "Restricted"} for _ in range(5)]
    score = compute_privacy_score(findings, [])
    assert score == 60


def test_privacy_score_combines_confidential_and_policy_violations():
    findings = [{"sensitivity_level": "Confidential"}]
    violations = [{"violated": True, "policy_name": "PII Protection Policy"}]
    score = compute_privacy_score(findings, violations)
    # min(1*10,25) for confidential + min(1*15,15) for the PII policy violation
    assert score == 25


def test_integrity_score_duplicate_ids_and_missing_and_invalid_formats():
    profiling_results = {
        "duplicate_values_in_id_columns": True,
        "missing_percentage_by_column": {"a": 10.0, "b": 2.0},
        "invalid_email_columns": [{"column": "email", "invalid_count": 1}],
        "invalid_date_columns": [],
    }
    score = compute_integrity_score(profiling_results)
    # 40 (dup) + 10 (1 high-missing column * 10) + 8 (1 invalid email * 8)
    assert score == 58


def test_compliance_score_sums_severity_points():
    violations = [
        {"violated": True, "severity": "High"},
        {"violated": True, "severity": "Medium"},
        {"violated": False, "severity": "High"},
    ]
    assert compute_compliance_score(violations) == 30


def test_risk_bands_at_boundaries():
    profiling = {
        "duplicate_values_in_id_columns": False,
        "missing_percentage_by_column": {},
        "invalid_email_columns": [],
        "invalid_date_columns": [],
    }
    low = compute_risk_score([], [], profiling)
    assert low["risk_level"] == "Low"
    assert low["governance_decision"] == "Approved"


def test_hard_override_requires_confirmed_restricted_pii():
    # An unconfirmed (needs_review) Restricted guess must NOT trigger the hard
    # override on its own -- only a confirmed finding should.
    pii_findings = [{"sensitivity_level": "Restricted", "needs_review": True}]
    profiling_results = {"duplicate_values_in_id_columns": True}
    decision, triggered = governance_decision("Medium", pii_findings, profiling_results)
    assert triggered is False
    assert decision == "Approved with Conditions"


def test_hard_override_triggers_with_confirmed_restricted_pii_and_duplicate_ids():
    pii_findings = [{"sensitivity_level": "Restricted", "needs_review": False}]
    profiling_results = {"duplicate_values_in_id_columns": True}
    decision, triggered = governance_decision("Medium", pii_findings, profiling_results)
    assert triggered is True
    assert decision == "Rejected Until Remediated"


def test_governance_decision_maps_risk_levels_when_no_override():
    profiling_results = {"duplicate_values_in_id_columns": False}
    assert governance_decision("Low", [], profiling_results) == ("Approved", False)
    assert governance_decision("Medium", [], profiling_results) == ("Approved with Conditions", False)
    assert governance_decision("High", [], profiling_results) == ("Requires Data Steward Review", False)
