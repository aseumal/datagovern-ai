import pandas as pd
from langgraph.types import Command

from app.agents.governance_graph import build_governance_graph, initial_state


def _make_graph_and_store(dataset_id: str, df: pd.DataFrame, filename: str = "test.csv"):
    store = {dataset_id: {"filename": filename, "dataframe": df}}
    graph = build_governance_graph(store)
    config = {"configurable": {"thread_id": dataset_id}}
    return graph, config


def _hard_override_dataset() -> pd.DataFrame:
    # A confirmed Restricted finding (credit_card_number matches the value
    # pattern at 100%, so it's not deferred to needs_review) plus a duplicate
    # ID column deterministically trips the hard override, regardless of the
    # exact weighted score -- verified empirically before writing these tests.
    return pd.DataFrame(
        {
            "customer_id": ["A", "A", "B", "C", "D"],
            "credit_card_number": [
                "4111111111111111", "4111111111111112", "4111111111111113",
                "4111111111111114", "4111111111111115",
            ],
            "email": ["a@example.com", "bad-email", "b@example.com", "c@example.com", "d@example.com"],
        }
    )


def test_clean_dataset_completes_without_pausing():
    df = pd.DataFrame({"record_id": ["A", "B", "C"], "category": ["x", "y", "z"]})
    graph, config = _make_graph_and_store("clean-1", df)

    result = graph.invoke(initial_state("clean-1", "test.csv"), config)

    assert "__interrupt__" not in result
    assert result["risk"]["risk_level"] == "Low"
    assert result["report"]  # report_node ran without waiting for review


def test_high_risk_dataset_pauses_for_human_review():
    graph, config = _make_graph_and_store("high-risk-1", _hard_override_dataset())

    result = graph.invoke(initial_state("high-risk-1", "test.csv"), config)

    assert "__interrupt__" in result
    assert result["requires_human_review"] is True
    assert "report" not in result or not result.get("report")

    snapshot = graph.get_state(config)
    assert snapshot.next == ("hitl_review_node",)


def test_resume_with_approval_produces_steward_approved_report():
    graph, config = _make_graph_and_store("high-risk-approve", _hard_override_dataset())
    graph.invoke(initial_state("high-risk-approve", "test.csv"), config)

    result = graph.invoke(Command(resume="approved"), config)

    assert "__interrupt__" not in result
    assert result["risk"]["governance_decision"] == "Approved by Data Steward"
    assert result["report"]["executive_summary"]


def test_resume_with_rejection_produces_steward_rejected_report():
    graph, config = _make_graph_and_store("high-risk-reject", _hard_override_dataset())
    graph.invoke(initial_state("high-risk-reject", "test.csv"), config)

    result = graph.invoke(Command(resume="rejected"), config)

    assert result["risk"]["governance_decision"] == "Rejected by Data Steward"


def test_pii_recheck_node_runs_automatically_when_confidence_low():
    df = pd.DataFrame({"full_name": ["Ana Reyes", "Ben Cruz", "Carla Santos"]})
    graph, config = _make_graph_and_store("recheck-test", df)

    result = graph.invoke(initial_state("recheck-test", "test.csv"), config)

    # The recheck node's fallback tags every processed finding with
    # "llm_recheck" -- its presence proves the conditional edge routed there.
    assert "llm_recheck" in result["pii"]
