"""orchestration/langgraph_workflow.py - VERSION A: LangGraph runtime.

Wires the five agent functions into a StateGraph over a shared
InvestigationState, then PAUSES at a human-review checkpoint:

    START -> intake -> evidence -> risk -> policy -> report
          -> human_review (interrupt) -> finalize -> END

Key ideas for a beginner:
    - A "node" is just a function that reads state and returns updates.
    - "Checkpoints" = LangGraph saving state after every node, so a paused
      investigation can be resumed hours later (even after a restart if a
      SQLite checkpointer is used).
    - interrupt() suspends the graph and hands the report to the caller;
      Command(resume=...) injects the analyst decision and continues.

How it connects: called by api/routes.py and tests; uses agents/* and
agents/human_review.py. NEVER calls the ADK workflow.
"""

import sqlite3
from typing import TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from agents.complaint_agent import process_complaint
from agents.transaction_agent import collect_transaction_and_device_evidence
from agents.risk_agent import analyze_risk
from agents.policy_agent import retrieve_policies
from agents.reporting_agent import generate_report
from agents.human_review import apply_analyst_decision


class InvestigationState(TypedDict, total=False):
    """Shared case state. total=False -> every key is optional; nodes only
    fill the keys they own. Carries inputs, per-agent outputs, the human
    decision and any node errors."""

    case_id: str
    complaint_text: str
    customer_id: str | None
    transaction_id: str | None
    allegation_type: str | None
    use_llm: bool                 # False = deterministic offline mode
    data_file: str | None         # fixture override for tools
    chroma_path: str | None       # fixture override for the policy index
    intake: dict
    evidence: dict
    risk: dict
    policy: dict
    report: dict
    analyst_decision: dict
    final_status: str
    errors: list[str]


def _errors(state: InvestigationState, node: str, exc: Exception) -> dict:
    """Append a node error without losing earlier ones."""
    return {"errors": state.get("errors", []) + [f"{node}: {exc}"]}


def intake_node(state: InvestigationState) -> dict:
    """Node 1: structured extraction from the complaint text."""
    try:
        return {"intake": process_complaint(
            state["complaint_text"],
            case_id=state.get("case_id"),
            customer_id=state.get("customer_id"),
            transaction_id=state.get("transaction_id"),
            allegation_type=state.get("allegation_type"),
            use_llm=state.get("use_llm", True))}
    except Exception as exc:
        return _errors(state, "intake", exc)


def evidence_node(state: InvestigationState) -> dict:
    """Node 2: transaction + device/auth evidence collection."""
    try:
        txn_id = state.get("intake", {}).get("transaction_id") or state.get("transaction_id")
        return {"evidence": collect_transaction_and_device_evidence(
            txn_id, data_file=state.get("data_file"))}
    except Exception as exc:
        return _errors(state, "evidence", exc)


def risk_node(state: InvestigationState) -> dict:
    """Node 3: indicators, contradictions, dispute history."""
    try:
        return {"risk": analyze_risk(
            state.get("intake", {}), state.get("evidence", {}),
            data_file=state.get("data_file"))}
    except Exception as exc:
        return _errors(state, "risk", exc)


def policy_node(state: InvestigationState) -> dict:
    """Node 4: cited policy retrieval (or abstention)."""
    try:
        return {"policy": retrieve_policies(
            state.get("intake", {}), state.get("risk", {}),
            chroma_path=state.get("chroma_path"))}
    except Exception as exc:
        return _errors(state, "policy", exc)


def report_node(state: InvestigationState) -> dict:
    """Node 5: assemble the normalized InvestigationReport."""
    try:
        return {"report": generate_report(
            state.get("intake", {}), state.get("evidence", {}),
            state.get("risk", {}), state.get("policy", {}))}
    except Exception as exc:
        return _errors(state, "report", exc)


def human_review_node(state: InvestigationState) -> dict:
    """Node 6: THE GATE. Pauses the graph until an analyst decision arrives
    via Command(resume=...). An invalid decision raises ValueError and the
    workflow stays paused - there is no path around the gate."""
    decision = interrupt({
        "case_id": state.get("case_id"),
        "awaiting": "analyst_decision",
        "report": state.get("report"),
        "instructions": "Analyst must approve or reject with a written rationale.",
    })
    return {"analyst_decision": apply_analyst_decision(
        state["report"], decision.get("analyst_id"),
        decision.get("decision"), decision.get("rationale"))}


# Explicit map - a "decision + d" suffix trick breaks on 'reject' ('rejectd').
STATUS_BY_DECISION = {"approve": "routing_approved", "reject": "routing_rejected"}


def finalize_node(state: InvestigationState) -> dict:
    """Node 7: stamp the final status from the recorded decision."""
    decision = state.get("analyst_decision", {})
    return {"final_status": STATUS_BY_DECISION.get(decision.get("decision"), "no_decision")}


def get_checkpointer(checkpoint_db: str = None):
    """Return a checkpointer: SQLite file when a path is given (state
    survives restarts), in-memory otherwise (tests, demos)."""
    if checkpoint_db:
        return SqliteSaver(sqlite3.connect(checkpoint_db, check_same_thread=False))
    return MemorySaver()


def build_workflow(checkpointer=None):
    """Compile the investigation graph. Nodes run in order; every transition
    is checkpointed when a checkpointer is attached."""
    builder = StateGraph(InvestigationState)
    for name, fn in [("intake", intake_node), ("evidence", evidence_node),
                     ("risk", risk_node), ("policy", policy_node),
                     ("report", report_node), ("human_review", human_review_node),
                     ("finalize", finalize_node)]:
        builder.add_node(name, fn)
    builder.add_edge(START, "intake")
    builder.add_edge("intake", "evidence")
    builder.add_edge("evidence", "risk")
    builder.add_edge("risk", "policy")
    builder.add_edge("policy", "report")
    builder.add_edge("report", "human_review")
    builder.add_edge("human_review", "finalize")
    builder.add_edge("finalize", END)
    return builder.compile(checkpointer=checkpointer or get_checkpointer())


def start_investigation(complaint_input: dict, thread_id: str = None,
                        checkpoint_db: str = None, checkpointer=None) -> dict:
    """Run intake->report and PAUSE at the human-review gate.

    Input:  complaint_input - keys matching InvestigationState inputs.
            thread_id       - checkpoint key (defaults to case_id).
            checkpoint_db   - optional SQLite path for durable checkpoints.
    Output: {"graph", "config", "state", "interrupted", "awaiting"}
    """
    graph = build_workflow(checkpointer or get_checkpointer(checkpoint_db))
    config = {"configurable": {"thread_id": thread_id or complaint_input["case_id"]}}
    graph.invoke(complaint_input, config)
    snapshot = graph.get_state(config)
    return {"graph": graph, "config": config, "state": snapshot.values,
            "interrupted": bool(snapshot.next),
            "awaiting": snapshot.next[0] if snapshot.next else None}


def resume_with_decision(graph, config: dict, analyst_id: str,
                         decision: str, rationale: str) -> dict:
    """Inject the analyst decision and run to completion.

    Returns the final state dict. Raises if the decision is invalid -
    the checkpoint then keeps the case paused for a retry.
    """
    graph.invoke(Command(resume={"analyst_id": analyst_id, "decision": decision,
                                 "rationale": rationale}), config)
    return graph.get_state(config).values
