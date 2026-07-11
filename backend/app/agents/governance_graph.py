"""
Governance Graph — Phase 8 agentic orchestration.

Wires the profiler, PII, policy, risk, recommendation, and report agents into
an actual LangGraph StateGraph with two real conditional decision points,
instead of a straight-line pipeline the user drives one button at a time:

    START -> profiler_node -> pii_node -> [confidence check]
                                 |-- any finding needs_review --> pii_recheck_node --+
                                 +-- all findings confident ------------------------->-- policy_node
             policy_node -> risk_node -> recommendation_node -> hitl_review_node -> report_node -> END

`hitl_review_node` is where the second decision point lives: it calls
`interrupt()` -- pausing the graph and persisting its state via the
checkpointer -- only when the risk assessment actually calls for a human
(High risk, or the hard-override "Rejected Until Remediated" decision).
Anything Low/Medium risk passes straight through. Resuming after a pause is
a `Command(resume=...)` invoke keyed by the same thread_id (we use the
dataset_id), which is the standard LangGraph interrupt/checkpoint pattern.

State intentionally does NOT hold the pandas DataFrame -- the checkpointer
serializes state to persist it across the interrupt/resume boundary, and a
DataFrame isn't msgpack-serializable. Nodes look the dataframe up from the
same in-memory DATASET_STORE the rest of the app already uses, keyed by
dataset_id.
"""

from __future__ import annotations

from typing import TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.agents.pii_detector import detect_pii
from app.agents.pii_recheck import recheck_low_confidence_findings
from app.agents.policy_matcher import check_policy_compliance
from app.agents.profiler import profile_dataset
from app.agents.recommendation_agent import generate_recommendations
from app.agents.report_generator import generate_report
from app.agents.risk_scorer import compute_risk_score

HIGH_RISK_LEVEL = "High"
HARD_OVERRIDE_DECISION = "Rejected Until Remediated"


class GovernanceState(TypedDict):
    dataset_id: str
    filename: str
    profiling_results: dict
    pii: dict
    policy_check: dict
    risk: dict
    recommendations: dict
    report: dict
    requires_human_review: bool
    review_outcome: str | None


def _requires_human_review(risk: dict) -> bool:
    return risk["risk_level"] == HIGH_RISK_LEVEL or risk["governance_decision"] == HARD_OVERRIDE_DECISION


def build_governance_graph(dataset_store: dict):
    def _dataframe(dataset_id: str):
        return dataset_store[dataset_id]["dataframe"]

    def profiler_node(state: GovernanceState) -> dict:
        return {"profiling_results": profile_dataset(_dataframe(state["dataset_id"]))}

    def pii_node(state: GovernanceState) -> dict:
        return {"pii": detect_pii(_dataframe(state["dataset_id"]))}

    def route_after_pii(state: GovernanceState) -> str:
        if state["pii"]["needs_review_count"] > 0:
            return "pii_recheck_node"
        return "policy_node"

    def pii_recheck_node(state: GovernanceState) -> dict:
        return {"pii": recheck_low_confidence_findings(state["pii"])}

    def policy_node(state: GovernanceState) -> dict:
        columns = list(_dataframe(state["dataset_id"]).columns.astype(str))
        return {"policy_check": check_policy_compliance(columns, state["pii"]["findings"])}

    def risk_node(state: GovernanceState) -> dict:
        risk = compute_risk_score(state["pii"]["findings"], state["policy_check"]["evaluations"], state["profiling_results"])
        return {"risk": risk, "requires_human_review": _requires_human_review(risk)}

    def recommendation_node(state: GovernanceState) -> dict:
        recommendations = generate_recommendations(
            state["profiling_results"], state["pii"]["findings"], state["policy_check"]["evaluations"], state["risk"]
        )
        return {"recommendations": recommendations}

    def hitl_review_node(state: GovernanceState) -> dict:
        if not state["requires_human_review"]:
            return {"review_outcome": None}

        decision = interrupt(
            {
                "message": "This dataset's risk assessment requires data steward review before a report is issued.",
                "governance_decision": state["risk"]["governance_decision"],
                "risk_level": state["risk"]["risk_level"],
                "governance_risk_score": state["risk"]["governance_risk_score"],
            }
        )
        return {"review_outcome": decision}

    def report_node(state: GovernanceState) -> dict:
        risk = state["risk"]
        if state["review_outcome"] == "approved":
            risk = {**risk, "governance_decision": "Approved by Data Steward"}
        elif state["review_outcome"] == "rejected":
            risk = {**risk, "governance_decision": "Rejected by Data Steward"}

        report = generate_report(
            state["dataset_id"],
            state["filename"],
            state["profiling_results"],
            state["pii"],
            state["policy_check"],
            risk,
            state["recommendations"],
        )
        return {"report": report, "risk": risk}

    graph = StateGraph(GovernanceState)
    graph.add_node("profiler_node", profiler_node)
    graph.add_node("pii_node", pii_node)
    graph.add_node("pii_recheck_node", pii_recheck_node)
    graph.add_node("policy_node", policy_node)
    graph.add_node("risk_node", risk_node)
    graph.add_node("recommendation_node", recommendation_node)
    graph.add_node("hitl_review_node", hitl_review_node)
    graph.add_node("report_node", report_node)

    graph.add_edge(START, "profiler_node")
    graph.add_edge("profiler_node", "pii_node")
    graph.add_conditional_edges("pii_node", route_after_pii, ["pii_recheck_node", "policy_node"])
    graph.add_edge("pii_recheck_node", "policy_node")
    graph.add_edge("policy_node", "risk_node")
    graph.add_edge("risk_node", "recommendation_node")
    graph.add_edge("recommendation_node", "hitl_review_node")
    graph.add_edge("hitl_review_node", "report_node")
    graph.add_edge("report_node", END)

    return graph.compile(checkpointer=MemorySaver())


def initial_state(dataset_id: str, filename: str) -> GovernanceState:
    return {
        "dataset_id": dataset_id,
        "filename": filename,
        "profiling_results": {},
        "pii": {},
        "policy_check": {},
        "risk": {},
        "recommendations": {},
        "report": {},
        "requires_human_review": False,
        "review_outcome": None,
    }
