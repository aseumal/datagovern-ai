from app.agents.policy_matcher import check_policy_compliance

TEST_POLICIES = [
    {
        "policy_id": "TEST-001",
        "policy_name": "PII Protection Policy",
        "rule_text": "Any field that could identify an individual must be masked or access-controlled.",
        "severity": "High",
    },
    {
        "policy_id": "TEST-002",
        "policy_name": "Retention Policy",
        "rule_text": "Datasets must not be retained longer than the stated business purpose requires.",
        "severity": "Low",
    },
]


def test_keyword_fallback_flags_pii_policy_when_sensitive_columns_present():
    # No ANTHROPIC_API_KEY in the test environment, so this always exercises
    # the keyword-based fallback -- deterministic and safe to assert on directly.
    pii_findings = [
        {"column": "email", "pii_type": "email", "sensitivity_level": "Confidential", "confidence": 0.95},
    ]
    result = check_policy_compliance(["email", "region"], pii_findings, TEST_POLICIES)

    assert result["llm_status"]["performed"] is False
    pii_policy = next(e for e in result["evaluations"] if e["policy_id"] == "TEST-001")
    assert pii_policy["violated"] is True
    assert "email" in pii_policy["applicable_columns"]

    retention_policy = next(e for e in result["evaluations"] if e["policy_id"] == "TEST-002")
    assert retention_policy["violated"] is False


def test_keyword_fallback_no_violation_without_pii_findings():
    result = check_policy_compliance(["region", "category"], [], TEST_POLICIES)
    assert all(not e["violated"] for e in result["evaluations"])
    assert result["violated_count"] == 0
    assert result["highest_severity"] is None


def test_default_policies_load_and_have_required_fields():
    from app.agents.policy_matcher import load_default_policies

    policies = load_default_policies()
    assert len(policies) >= 1
    for policy in policies:
        assert {"policy_id", "policy_name", "rule_text", "severity"} <= policy.keys()
        assert policy["severity"] in ("High", "Medium", "Low")
