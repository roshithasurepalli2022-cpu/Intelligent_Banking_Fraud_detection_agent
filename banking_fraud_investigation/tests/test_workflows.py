"""tests/test_workflows.py - End-to-end runtime tests (scenarios 5, 9, 10).

Covers LangGraph and Google ADK separately: pause at the gate, approve /
reject, mandatory rationale, and outage degradation. Parity comparisons
live in test_parity.py.
"""

import pytest

from agents.human_review import apply_analyst_decision
from orchestration import google_adk_workflow as adk
from orchestration import langgraph_workflow as lg


def input_for(complaint: dict, chroma_path: str) -> dict:
    """Workflow input dict - identical fixtures both frameworks."""
    return {**complaint, "use_llm": False, "chroma_path": chroma_path}


# --- LangGraph ---------------------------------------------------------------
def test_langgraph_pauses_then_approves(data, chroma_path):
    run = lg.start_investigation(input_for(data["complaints"]["BFS-FRD-1001"], chroma_path))
    assert run["interrupted"] is True and run["awaiting"] == "human_review"
    assert run["state"]["report"]["status"] == "awaiting_analyst_review"

    final = lg.resume_with_decision(run["graph"], run["config"], "analyst-t",
                                    "approve", "Evidence supports priority review.")
    assert final["final_status"] == "routing_approved"
    assert final["analyst_decision"]["final_routing"] == "priority_review_queue"
    assert final["analyst_decision"]["analyst_id"] == "analyst-t"


def test_langgraph_reject_routes_to_reassessment(data, chroma_path):
    run = lg.start_investigation(input_for(data["complaints"]["BFS-FRD-1003"], chroma_path))
    final = lg.resume_with_decision(run["graph"], run["config"], "analyst-t",
                                    "reject", "Beneficiary check needed first.")
    assert final["final_status"] == "routing_rejected"
    assert final["analyst_decision"]["final_routing"] == "returned_for_reassessment"


# --- Google ADK --------------------------------------------------------------
def test_adk_pauses_then_approves(data, chroma_path):
    run = adk.start_investigation(input_for(data["complaints"]["BFS-FRD-1002"], chroma_path))
    assert run["interrupted"] is True and run["awaiting"] == "analyst_decision"

    final = adk.resume_with_decision(run, "analyst-t", "approve",
                                     "Matching pair verified per policy.")
    assert final["final_status"] == "routing_approved"
    assert final["analyst_decision"]["final_routing"] == "duplicate_resolution_queue"


def test_adk_reject(data, chroma_path):
    run = adk.start_investigation(input_for(data["complaints"]["BFS-FRD-1001"], chroma_path))
    final = adk.resume_with_decision(run, "analyst-t", "reject",
                                     "Auth evidence still pending.")
    assert final["analyst_decision"]["final_routing"] == "returned_for_reassessment"


# --- Scenario 9: missing rationale is rejected at the gate --------------------
def test_missing_rationale_raises():
    report = {"report_id": "RPT-X", "recommendation": {"route": "standard_review_queue"}}
    with pytest.raises(ValueError, match="rationale"):
        apply_analyst_decision(report, "analyst-t", "approve", "")
    with pytest.raises(ValueError):
        apply_analyst_decision(report, "", "approve", "no analyst id")
    with pytest.raises(ValueError):
        apply_analyst_decision(report, "analyst-t", "maybe", "invalid decision")


def test_langgraph_invalid_decision_stays_paused(data, chroma_path):
    run = lg.start_investigation(input_for(data["complaints"]["BFS-FRD-1002"], chroma_path))
    with pytest.raises(ValueError):
        lg.resume_with_decision(run["graph"], run["config"], "analyst-t", "approve", "")


# --- Scenario 5: evidence service outage degrades gracefully ------------------
def test_outage_routes_to_request_info(data, chroma_path, monkeypatch):
    import tools.device_tools as dt
    import tools.transaction_tools as tt
    monkeypatch.setattr(tt, "SERVICE_AVAILABLE", False)
    monkeypatch.setattr(dt, "SERVICE_AVAILABLE", False)

    run = lg.start_investigation(input_for(data["complaints"]["BFS-FRD-1001"], chroma_path))
    risk = run["state"]["risk"]
    assert "transaction_service" in risk["unavailable_evidence"]
    assert run["state"]["report"]["recommendation"]["route"] == "request_additional_information"
