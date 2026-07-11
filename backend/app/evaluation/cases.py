"""
Labeled evaluation fixtures for the profiler, PII, policy, and risk agents.

Each EvalCase pairs a small hand-crafted dataset with the outcome a correctly
behaving pipeline should produce. Ground truth reflects the system's
*intended* behavior, not just a literal fact about the data -- e.g.
`full_name` and `customer_id` are expected to land in `expected_needs_review`
rather than a confident sensitivity label, because ambiguous-name columns
are deliberately deferred to the LLM re-check rather than guessed at
confidently. That's the correct behavior for this system, not a gap.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass
class EvalCase:
    name: str
    dataframe: pd.DataFrame
    expected_pii: dict[str, str]  # column -> sensitivity_level, for confidently-detected PII only
    expected_needs_review: set[str]  # columns expected to be deferred for LLM re-check
    expected_quality_level: str
    expected_duplicate_ids: bool
    expected_invalid_email_columns: set[str]
    expected_invalid_date_columns: set[str]
    expected_risk_level: str
    expected_governance_decision: str


def _customer_dataset_with_issues() -> pd.DataFrame:
    # Mirrors sample_data/customer_dataset_with_issues.csv
    return pd.DataFrame(
        {
            "customer_id": [
                "CUST-1001", "CUST-1002", "CUST-1003", "CUST-1004", "CUST-1005",
                "CUST-1002", "CUST-1006", "CUST-1007", "CUST-1008", "CUST-1009",
            ],
            "full_name": [
                "Ana Reyes", "Ben Cruz", "Carla Santos", None, "Eli Torres",
                "Ben Cruz", "Faye Ong", "Gio Ramos", "Hana Cruz", "Ivan Bautista",
            ],
            "email": [
                "ana.reyes@example.com", "ben.cruz@example.com", "carla.santos[at]example.com",
                "dana.lim@example.com", "eli.torres@example.com", "ben.cruz@example.com",
                "faye.ong@example.com", None, "hana.cruz@example.com", "ivan.bautista@example.com",
            ],
            "signup_date": [
                "2024-01-15", "2024-02-03", "2024-02-30", "2024-03-10", "not-a-date",
                "2024-02-03", "2024-04-22", "2024-05-01", "2024-05-18", "2024-06-09",
            ],
            "phone": [
                "09171234567", "09181234568", "09191234569", None, "09201234570",
                "09181234568", "09211234571", "09221234572", "09231234573", None,
            ],
            "region": [
                "NCR", "Region IV-A", "Region III", "NCR", "Region VII",
                "Region IV-A", "NCR", "Region VI", "Region XI", "NCR",
            ],
        }
    )


def _clean_dataset() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "record_id": ["REC-1", "REC-2", "REC-3", "REC-4", "REC-5"],
            "category": ["A", "B", "A", "C", "B"],
            "region": ["NCR", "Region III", "Region IV-A", "NCR", "Region VI"],
        }
    )


def _mixed_issues_dataset() -> pd.DataFrame:
    # Duplicate ID + missing values + invalid formats, but only Confidential
    # (not Restricted) PII -- exercises the Medium risk band without
    # triggering the hard-override rejection.
    return pd.DataFrame(
        {
            "record_id": [
                "REC-1", "REC-2", "REC-2", "REC-4", "REC-5",
                "REC-6", "REC-7", "REC-8", "REC-9", "REC-10",
            ],
            "category": ["A", "B", None, "C", "B", "A", None, "C", "B", "A"],
            "region": [
                "NCR", "Region III", "Region IV-A", "NCR", "Region VI",
                "NCR", "Region III", "Region IV-A", None, "NCR",
            ],
            "notes": [None, None, "x", "y", "z", "w", None, "v", "u", "t"],
            "contact_email": [
                "a@example.com", "not-an-email", "b@example.com", "c@example.com", "d@example.com",
                "e@example.com", "f@example.com", "g@example.com", "h@example.com", "i@example.com",
            ],
            "created_date": [
                "2024-01-01", "2024-01-02", "2024-01-03", "invalid-date", "2024-01-05",
                "2024-01-06", "2024-01-07", "2024-01-08", "2024-01-09", "2024-01-10",
            ],
        }
    )


EVAL_CASES: list[EvalCase] = [
    EvalCase(
        name="customer_dataset_with_issues",
        dataframe=_customer_dataset_with_issues(),
        expected_pii={"email": "Confidential", "phone": "Confidential"},
        expected_needs_review={"full_name", "customer_id"},
        expected_quality_level="Poor",
        expected_duplicate_ids=True,
        expected_invalid_email_columns={"email"},
        expected_invalid_date_columns={"signup_date"},
        expected_risk_level="High",
        expected_governance_decision="Requires Data Steward Review",
    ),
    EvalCase(
        name="clean_dataset",
        dataframe=_clean_dataset(),
        expected_pii={},
        # `record_id` still trips the ambiguous ID-name heuristic (unique values,
        # "_id" suffix) even though this dataset has no real PII -- correct,
        # cautious behavior: any ID-like column gets deferred for review,
        # regardless of whether it turns out to matter.
        expected_needs_review={"record_id"},
        expected_quality_level="Good",
        expected_duplicate_ids=False,
        expected_invalid_email_columns=set(),
        expected_invalid_date_columns=set(),
        expected_risk_level="Low",
        expected_governance_decision="Approved",
    ),
    EvalCase(
        name="mixed_issues_dataset",
        dataframe=_mixed_issues_dataset(),
        expected_pii={"contact_email": "Confidential"},
        expected_needs_review={"record_id"},
        expected_quality_level="Poor",
        expected_duplicate_ids=True,
        expected_invalid_email_columns={"contact_email"},
        expected_invalid_date_columns={"created_date"},
        expected_risk_level="Medium",
        expected_governance_decision="Approved with Conditions",
    ),
]
