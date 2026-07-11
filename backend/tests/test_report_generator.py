import pandas as pd

from app.agents.pii_detector import detect_pii
from app.agents.policy_matcher import check_policy_compliance
from app.agents.profiler import profile_dataset
from app.agents.recommendation_agent import generate_recommendations
from app.agents.report_generator import generate_report
from app.agents.risk_scorer import compute_risk_score


def _run_pipeline(df: pd.DataFrame):
    profiling = profile_dataset(df)
    pii = detect_pii(df)
    policy = check_policy_compliance(list(df.columns), pii["findings"])
    risk = compute_risk_score(pii["findings"], policy["evaluations"], profiling)
    recommendations = generate_recommendations(profiling, pii["findings"], policy["evaluations"], risk)
    return profiling, pii, policy, risk, recommendations


def test_malicious_column_name_and_values_are_escaped_in_report():
    # A column name and a cell value both carry HTML/JS payloads. The
    # rendered report must not contain either verbatim -- a CSV is untrusted
    # input, and the downloaded report is opened directly in a browser.
    df = pd.DataFrame(
        {
            "customer_id": ["A", "A"],
            "<script>alert('xss')</script>": ["val1", "val2"],
            "email": ["<img src=x onerror=alert(1)>@example.com", "ok@example.com"],
        }
    )
    profiling, pii, policy, risk, recommendations = _run_pipeline(df)

    report = generate_report("test-id", "malicious.csv", profiling, pii, policy, risk, recommendations)
    html = report["html_report"]

    assert "<script>alert" not in html
    assert "<img src=x onerror" not in html
    assert "&lt;script&gt;" in html


def test_report_contains_executive_summary_and_decision():
    df = pd.DataFrame({"category": ["a", "b", "c"]})
    profiling, pii, policy, risk, recommendations = _run_pipeline(df)

    report = generate_report("test-id", "clean.csv", profiling, pii, policy, risk, recommendations)

    assert report["executive_summary"]
    assert risk["governance_decision"] in report["html_report"]
    assert report["llm_status"]["performed"] is False  # no API key in the test environment
