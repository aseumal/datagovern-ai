import pandas as pd

from app.agents.pii_detector import detect_pii


def test_email_column_detected_with_high_confidence():
    df = pd.DataFrame({"email": ["a@example.com", "b@example.com", "c@example.com"]})
    result = detect_pii(df)
    finding = next(f for f in result["findings"] if f["column"] == "email")
    assert finding["sensitivity_level"] == "Confidential"
    assert finding["confidence"] >= 0.7
    assert finding["needs_review"] is False


def test_phone_column_detected():
    df = pd.DataFrame({"phone": ["09171234567", "09181234568", "09191234569"]})
    result = detect_pii(df)
    finding = next(f for f in result["findings"] if f["column"] == "phone")
    assert finding["pii_type"] == "phone_number"
    assert finding["sensitivity_level"] == "Confidential"


def test_ambiguous_id_column_flagged_for_review_not_confidently_classified():
    df = pd.DataFrame({"ref_code": ["X1", "X2", "X3"]})
    result = detect_pii(df)
    finding = next(f for f in result["findings"] if f["column"] == "ref_code")
    assert finding["needs_review"] is True
    assert finding["confidence"] < 0.7


def test_no_findings_when_no_pii_like_columns():
    df = pd.DataFrame({"category": ["a", "b", "c"], "count": ["1", "2", "3"]})
    result = detect_pii(df)
    assert result["findings"] == []
    assert result["highest_sensitivity"] is None


def test_examples_are_masked_not_raw():
    df = pd.DataFrame({"email": ["ana.reyes@example.com"]})
    result = detect_pii(df)
    finding = next(f for f in result["findings"] if f["column"] == "email")
    assert "ana.reyes@example.com" not in finding["examples"]
    assert all("*" in example for example in finding["examples"])


def test_highest_sensitivity_prefers_restricted_over_confidential():
    df = pd.DataFrame(
        {
            "email": ["a@example.com", "b@example.com"],
            "national_id": ["123456789", "987654321"],
        }
    )
    result = detect_pii(df)
    assert result["highest_sensitivity"] == "Restricted"
