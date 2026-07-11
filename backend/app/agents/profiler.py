"""
Data Profiler Agent.

Phase 2 scope: given a parsed dataset (all columns as raw strings), compute
per-column stats, flag duplicate ID columns, invalid email/date formats, and
an overall data-quality score.

Pure function, no FastAPI/HTTP concerns -- mirrors the style of
app/services/csv_service.py. Output keys line up with the profiling_results
contract assumed by the risk-scoring formulas in the revised design doc
(duplicate_values_in_id_columns, missing_percentage_by_column,
invalid_email_columns, invalid_date_columns), so later phases can consume
this directly.
"""

from __future__ import annotations

import re

import pandas as pd

ID_COLUMN_NAME_PATTERN = re.compile(r"(^|_)(id|code|ref)($|_)", re.IGNORECASE)
EMAIL_COLUMN_NAME_PATTERN = re.compile(r"email", re.IGNORECASE)
DATE_COLUMN_NAME_PATTERN = re.compile(r"date|_at$|dob", re.IGNORECASE)

EMAIL_VALUE_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

ID_UNIQUENESS_THRESHOLD = 0.95
MAX_EXAMPLES = 5


def _non_null_values(series: pd.Series) -> pd.Series:
    return series[series.notna() & (series.astype(str).str.strip() != "")]


def _looks_like_id_column(column_name: str, series: pd.Series) -> bool:
    if ID_COLUMN_NAME_PATTERN.search(column_name):
        return True
    values = _non_null_values(series)
    if len(values) == 0:
        return False
    return (values.nunique() / len(values)) > ID_UNIQUENESS_THRESHOLD


def _profile_column(column_name: str, series: pd.Series, total_rows: int) -> dict:
    non_null = _non_null_values(series)
    missing_count = total_rows - len(non_null)
    missing_percentage = round((missing_count / total_rows) * 100, 2) if total_rows else 0.0
    unique_count = int(non_null.nunique())
    unique_percentage = round((unique_count / len(non_null)) * 100, 2) if len(non_null) else 0.0

    if EMAIL_COLUMN_NAME_PATTERN.search(column_name):
        dtype_guess = "email"
    elif DATE_COLUMN_NAME_PATTERN.search(column_name):
        dtype_guess = "date"
    elif len(non_null) > 0 and non_null.str.match(r"^-?\d+(\.\d+)?$").all():
        dtype_guess = "numeric"
    else:
        dtype_guess = "text"

    return {
        "column": column_name,
        "missing_count": int(missing_count),
        "missing_percentage": missing_percentage,
        "unique_count": unique_count,
        "unique_percentage": unique_percentage,
        "dtype_guess": dtype_guess,
    }


def _find_duplicate_id_columns(df: pd.DataFrame) -> list[dict]:
    details = []
    for column_name in df.columns:
        series = df[column_name]
        if not _looks_like_id_column(column_name, series):
            continue
        non_null = _non_null_values(series)
        duplicate_count = int(len(non_null) - non_null.nunique())
        if duplicate_count > 0:
            details.append({"column": column_name, "duplicate_count": duplicate_count})
    return details


def _find_invalid_email_columns(df: pd.DataFrame) -> list[dict]:
    findings = []
    for column_name in df.columns:
        if not EMAIL_COLUMN_NAME_PATTERN.search(column_name):
            continue
        non_null = _non_null_values(df[column_name])
        invalid = non_null[~non_null.str.match(EMAIL_VALUE_PATTERN)]
        if len(invalid) > 0:
            findings.append(
                {
                    "column": column_name,
                    "invalid_count": int(len(invalid)),
                    "examples": invalid.head(MAX_EXAMPLES).tolist(),
                }
            )
    return findings


def _find_invalid_date_columns(df: pd.DataFrame) -> list[dict]:
    findings = []
    for column_name in df.columns:
        if not DATE_COLUMN_NAME_PATTERN.search(column_name):
            continue
        non_null = _non_null_values(df[column_name])
        if len(non_null) == 0:
            continue
        parsed = pd.to_datetime(non_null, errors="coerce")
        invalid = non_null[parsed.isna()]
        if len(invalid) > 0:
            findings.append(
                {
                    "column": column_name,
                    "invalid_count": int(len(invalid)),
                    "examples": invalid.head(MAX_EXAMPLES).tolist(),
                }
            )
    return findings


def _compute_quality_score(
    missing_percentage_by_column: dict[str, float],
    has_duplicate_ids: bool,
    invalid_email_columns: list[dict],
    invalid_date_columns: list[dict],
    total_rows: int,
) -> int:
    score = 100.0

    avg_missing_pct = (
        sum(missing_percentage_by_column.values()) / len(missing_percentage_by_column)
        if missing_percentage_by_column
        else 0.0
    )
    score -= min(avg_missing_pct, 40)

    if has_duplicate_ids:
        score -= 25

    for finding in invalid_email_columns + invalid_date_columns:
        invalid_rate = finding["invalid_count"] / total_rows if total_rows else 0
        score -= min(invalid_rate * 100, 15)

    return max(0, round(score))


def _quality_level(score: int) -> str:
    if score >= 80:
        return "Good"
    if score >= 50:
        return "Fair"
    return "Poor"


def profile_dataset(df: pd.DataFrame) -> dict:
    total_rows = int(df.shape[0])

    column_profiles = [
        _profile_column(column_name, df[column_name], total_rows) for column_name in df.columns
    ]
    missing_percentage_by_column = {
        profile["column"]: profile["missing_percentage"] for profile in column_profiles
    }

    duplicate_id_details = _find_duplicate_id_columns(df)
    invalid_email_columns = _find_invalid_email_columns(df)
    invalid_date_columns = _find_invalid_date_columns(df)

    quality_score = _compute_quality_score(
        missing_percentage_by_column,
        bool(duplicate_id_details),
        invalid_email_columns,
        invalid_date_columns,
        total_rows,
    )

    return {
        "column_profiles": column_profiles,
        "missing_percentage_by_column": missing_percentage_by_column,
        "duplicate_values_in_id_columns": bool(duplicate_id_details),
        "duplicate_id_details": duplicate_id_details,
        "invalid_email_columns": invalid_email_columns,
        "invalid_date_columns": invalid_date_columns,
        "quality_score": quality_score,
        "quality_level": _quality_level(quality_score),
    }
