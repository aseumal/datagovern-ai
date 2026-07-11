"""
Evaluation harness -- Phase 9.

Runs the deterministic agents (profiler, PII detector, policy matcher, risk
scorer) against the labeled fixtures in `cases.py` and reports how well
actual behavior matches expected ground truth: per-case checks, plus
aggregate precision/recall for PII and needs-review detection across all
fixtures combined.

This does NOT exercise the LLM-backed paths (PII re-check, policy LLM
reasoning, recommendations, report summary) -- those are non-deterministic
and already have their own fallback-path tests in `tests/`. This harness is
about measuring the deterministic rule-based agents' accuracy against known
answers, which is what "evaluation" means for this kind of system.

Run with: python -m app.evaluation.run_eval
"""

from __future__ import annotations

from app.agents.pii_detector import detect_pii
from app.agents.policy_matcher import check_policy_compliance
from app.agents.profiler import profile_dataset
from app.agents.risk_scorer import compute_risk_score
from app.evaluation.cases import EVAL_CASES, EvalCase


def _run_case(case: EvalCase) -> dict:
    df = case.dataframe
    profiling = profile_dataset(df)
    pii = detect_pii(df)
    policy = check_policy_compliance(list(df.columns), pii["findings"])
    risk = compute_risk_score(pii["findings"], policy["evaluations"], profiling)

    actual_pii = {f["column"]: f["sensitivity_level"] for f in pii["findings"] if not f["needs_review"]}
    actual_needs_review = {f["column"] for f in pii["findings"] if f["needs_review"]}
    actual_invalid_email = {c["column"] for c in profiling["invalid_email_columns"]}
    actual_invalid_date = {c["column"] for c in profiling["invalid_date_columns"]}

    checks = {
        "pii": actual_pii == case.expected_pii,
        "needs_review": actual_needs_review == case.expected_needs_review,
        "quality_level": profiling["quality_level"] == case.expected_quality_level,
        "duplicate_ids": profiling["duplicate_values_in_id_columns"] == case.expected_duplicate_ids,
        "invalid_email_columns": actual_invalid_email == case.expected_invalid_email_columns,
        "invalid_date_columns": actual_invalid_date == case.expected_invalid_date_columns,
        "risk_level": risk["risk_level"] == case.expected_risk_level,
        "governance_decision": risk["governance_decision"] == case.expected_governance_decision,
    }

    return {
        "case": case,
        "actual_pii": actual_pii,
        "actual_needs_review": actual_needs_review,
        "checks": checks,
        "passed": all(checks.values()),
    }


def _precision_recall(true_positives: int, false_positives: int, false_negatives: int) -> tuple[float, float]:
    precision = true_positives / (true_positives + false_positives) if (true_positives + false_positives) else 1.0
    recall = true_positives / (true_positives + false_negatives) if (true_positives + false_negatives) else 1.0
    return precision, recall


def _aggregate_pii_metrics(results: list[dict]) -> tuple[float, float]:
    tp = fp = fn = 0
    for result in results:
        expected = result["case"].expected_pii
        actual = result["actual_pii"]
        for column, sensitivity in actual.items():
            if expected.get(column) == sensitivity:
                tp += 1
            else:
                fp += 1
        for column in expected:
            if column not in actual:
                fn += 1
    return _precision_recall(tp, fp, fn)


def _aggregate_needs_review_metrics(results: list[dict]) -> tuple[float, float]:
    tp = fp = fn = 0
    for result in results:
        expected = result["case"].expected_needs_review
        actual = result["actual_needs_review"]
        tp += len(actual & expected)
        fp += len(actual - expected)
        fn += len(expected - actual)
    return _precision_recall(tp, fp, fn)


def run_evaluation(verbose: bool = True) -> bool:
    results = [_run_case(case) for case in EVAL_CASES]

    if verbose:
        print(f"{'CASE':<32} {'RESULT':<6} FAILED CHECKS")
        print("-" * 70)
        for result in results:
            failed = [name for name, ok in result["checks"].items() if not ok]
            status = "PASS" if result["passed"] else "FAIL"
            print(f"{result['case'].name:<32} {status:<6} {', '.join(failed)}")

        pii_precision, pii_recall = _aggregate_pii_metrics(results)
        nr_precision, nr_recall = _aggregate_needs_review_metrics(results)

        print()
        print(f"PII detection      -- precision: {pii_precision:.2f}  recall: {pii_recall:.2f}")
        print(f"Needs-review flags -- precision: {nr_precision:.2f}  recall: {nr_recall:.2f}")
        print()
        passed_count = sum(1 for r in results if r["passed"])
        print(f"{passed_count}/{len(results)} cases fully passed all checks.")

    return all(r["passed"] for r in results)


if __name__ == "__main__":
    import sys

    success = run_evaluation()
    sys.exit(0 if success else 1)
