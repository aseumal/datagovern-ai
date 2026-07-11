import pandas as pd

from app.agents.profiler import profile_dataset


def test_clean_dataset_scores_good_quality():
    df = pd.DataFrame({"id": ["A", "B", "C"], "category": ["x", "y", "z"]})
    result = profile_dataset(df)
    assert result["quality_score"] == 100
    assert result["quality_level"] == "Good"
    assert result["duplicate_values_in_id_columns"] is False
    assert result["invalid_email_columns"] == []
    assert result["invalid_date_columns"] == []


def test_duplicate_id_column_detected():
    # All-string columns, matching the real contract: csv_service.py always
    # parses uploads with dtype=str, so profile_dataset is never handed a
    # non-string column in production.
    df = pd.DataFrame({"customer_id": ["A", "A", "B"], "value": ["1", "2", "3"]})
    result = profile_dataset(df)
    assert result["duplicate_values_in_id_columns"] is True
    assert result["duplicate_id_details"] == [{"column": "customer_id", "duplicate_count": 1}]


def test_invalid_email_format_detected():
    df = pd.DataFrame({"email": ["a@example.com", "not-an-email", "b@example.com"]})
    result = profile_dataset(df)
    assert [c["column"] for c in result["invalid_email_columns"]] == ["email"]
    assert result["invalid_email_columns"][0]["invalid_count"] == 1


def test_invalid_date_format_detected():
    df = pd.DataFrame({"signup_date": ["2024-01-01", "not-a-date", "2024-02-30"]})
    result = profile_dataset(df)
    assert [c["column"] for c in result["invalid_date_columns"]] == ["signup_date"]
    # "not-a-date" and Feb 30 (invalid calendar date) should both fail to parse
    assert result["invalid_date_columns"][0]["invalid_count"] == 2


def test_missing_percentage_calculated_per_column():
    df = pd.DataFrame({"a": ["x", None, "z", "w"], "b": ["1", "2", "3", "4"]})
    result = profile_dataset(df)
    assert result["missing_percentage_by_column"]["a"] == 25.0
    assert result["missing_percentage_by_column"]["b"] == 0.0


def test_quality_score_degrades_with_multiple_issues():
    df = pd.DataFrame(
        {
            "customer_id": ["A", "A", "B", "C"],
            "email": ["a@example.com", "bad-email", "b@example.com", "c@example.com"],
        }
    )
    result = profile_dataset(df)
    assert result["quality_score"] < 100
    assert result["quality_level"] in ("Fair", "Poor")
