"""orchestration/google_adk_workflow.py - VERSION B: Google ADK runtime.

The SAME investigation as LangGraph, expressed with Google ADK primitives:

    investigation_coordinator (SequentialAgent)
        -> IntakeStage -> EvidenceStage -> RiskStage
        -> PolicyStage -> ReportingStage

    review_coordinator (SequentialAgent)  [runs only after the gate opens]
        -> HumanReviewGate -> FinalizeStage

ADK mapping for a beginner:
    - "Agent"     = a processing unit. We use custom BaseAgent stages that
                    run our shared functions - deterministic and testable
                    (an LlmAgent could call them as tools, but LLM loops add
                    latency/quota with no benefit for fixed steps).
    - "Session state" = ADK's shared memory, like LangGraph's state. Stages
                    publish results via EventActions(state_delta=...).
    - "Human gate"    = the APPLICATION pauses between two pipeline runs.
                    Nothing can reach the review stages until the analyst
                    decision is placed in session state by the caller.

How it connects: same agents/* functions; produces the identical
InvestigationReport schema. NEVER imports the LangGraph workflow.
"""

import asyncio
from typing import ClassVar

from google.adk.agents import BaseAgent, SequentialAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event, EventActions
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from agents.complaint_agent import process_complaint
from agents.transaction_agent import collect_transaction_and_device_evidence
from agents.risk_agent import analyze_risk
from agents.policy_agent import retrieve_policies
from agents.reporting_agent import generate_report
from agents.human_review import apply_analyst_decision

APP_NAME = "fintrust_investigation"
USER_ID = "fintrust_system"


class StageAgent(BaseAgent):
    """A specialized ADK agent that runs ONE shared investigation function
    and publishes its output dict into session state.

    output_key names match LangGraph's state keys on purpose - that is what
    makes the normalized outputs comparable across runtimes.
    """

    output_key: ClassVar[str] = ""

    async def _run_async_impl(self, ctx: InvocationContext):
        try:
            result = self.execute(dict(ctx.session.state))
        except Exception as exc:  # same graceful-degradation rule as LangGraph
            errors = list(ctx.session.state.get("errors", [])) + [f"{self.name}: {exc}"]
            yield Event(author=self.name,
                        actions=EventActions(state_delta={"errors": errors}))
            return
        yield Event(author=self.name,
                    actions=EventActions(state_delta={self.output_key: result}))

    def execute(self, state: dict) -> dict:
        raise NotImplementedError


class IntakeStage(StageAgent):
    output_key = "intake"

    def execute(self, s):
        return process_complaint(
            s["complaint_text"], case_id=s.get("case_id"),
            customer_id=s.get("customer_id"), transaction_id=s.get("transaction_id"),
            allegation_type=s.get("allegation_type"), use_llm=s.get("use_llm", True))


class EvidenceStage(StageAgent):
    output_key = "evidence"

    def execute(self, s):
        txn_id = (s.get("intake") or {}).get("transaction_id") or s.get("transaction_id")
        return collect_transaction_and_device_evidence(txn_id, data_file=s.get("data_file"))


class RiskStage(StageAgent):
    output_key = "risk"

    def execute(self, s):
        return analyze_risk(s.get("intake") or {}, s.get("evidence") or {},
                            data_file=s.get("data_file"))


class PolicyStage(StageAgent):
    output_key = "policy"

    def execute(self, s):
        return retrieve_policies(s.get("intake") or {}, s.get("risk") or {},
                                 chroma_path=s.get("chroma_path"))


class ReportingStage(StageAgent):
    output_key = "report"

    def execute(self, s):
        return generate_report(s.get("intake") or {}, s.get("evidence") or {},
                               s.get("risk") or {}, s.get("policy") or {})


class HumanReviewGate(StageAgent):
    """The enforced gate: runs ONLY when the application has injected
    'analyst_decision_input' into session state. Invalid input raises -
    the review pipeline stops, no routing is applied."""

    output_key = "analyst_decision"

    def execute(self, s):
        decision = s.get("analyst_decision_input") or {}
        return apply_analyst_decision(s["report"], decision.get("analyst_id"),
                                      decision.get("decision"), decision.get("rationale"))


# Explicit map - a "decision + d" suffix trick breaks on 'reject' ('rejectd').
STATUS_BY_DECISION = {"approve": "routing_approved", "reject": "routing_rejected"}


class FinalizeStage(StageAgent):
    output_key = "final_status"

    def execute(self, s):
        d = s.get("analyst_decision") or {}
        return STATUS_BY_DECISION.get(d.get("decision"), "no_decision")


# The coordinator: a SequentialAgent runs its specialist sub-agents in order.
investigation_coordinator = SequentialAgent(
    name="investigation_coordinator",
    description="Runs intake -> evidence -> risk -> policy -> report.",
    sub_agents=[
        IntakeStage(name="intake_agent"),
        EvidenceStage(name="evidence_agent"),
        RiskStage(name="risk_agent"),
        PolicyStage(name="policy_agent"),
        ReportingStage(name="reporting_agent"),
    ],
)

review_coordinator = SequentialAgent(
    name="review_coordinator",
    description="Applies the analyst decision and finalizes routing.",
    sub_agents=[
        HumanReviewGate(name="human_review_gate"),
        FinalizeStage(name="finalize_agent"),
    ],
)


async def _run_pipeline(agent, session_service, session_id, message: str) -> dict:
    """Run one ADK pipeline to completion and return session state."""
    runner = Runner(agent=agent, app_name=APP_NAME, session_service=session_service)
    content = types.Content(role="user", parts=[types.Part(text=message)])
    async for _ in runner.run_async(user_id=USER_ID, session_id=session_id,
                                    new_message=content):
        pass  # events stream by; results land in session state
    session = await session_service.get_session(
        app_name=APP_NAME, user_id=USER_ID, session_id=session_id)
    return dict(session.state)


def start_investigation(complaint_input: dict, session_id: str = None) -> dict:
    """Run the investigation pipeline, then STOP - the human gate is an
    application-level pause before the review pipeline may run.

    Returns {"session_service", "session_id", "state", "interrupted",
             "awaiting"} - keep this handle to resume later.
    """
    session_id = session_id or complaint_input["case_id"]
    session_service = InMemorySessionService()

    async def _go():
        await session_service.create_session(
            app_name=APP_NAME, user_id=USER_ID, session_id=session_id,
            state=dict(complaint_input))
        return await _run_pipeline(investigation_coordinator, session_service,
                                   session_id, "Begin investigation.")

    state = asyncio.run(_go())
    return {"session_service": session_service, "session_id": session_id,
            "state": state,
            "interrupted": "report" in state and "analyst_decision" not in state,
            "awaiting": "analyst_decision" if "report" in state else None}


def resume_with_decision(run: dict, analyst_id: str, decision: str,
                         rationale: str) -> dict:
    """Inject the analyst decision into session state (the application-level
    gate opening), then run the review pipeline. Invalid decisions raise
    ValueError and nothing is routed.

    Returns the final session-state dict (same normalized shape as LangGraph).
    """
    session_service = run["session_service"]
    session_id = run["session_id"]

    async def _go():
        session = await session_service.get_session(
            app_name=APP_NAME, user_id=USER_ID, session_id=session_id)
        # The gate opens by APPENDING AN EVENT carrying the decision -
        # ADK's proper mechanism for injecting external input into state
        # (and it leaves an auditable event in the session history).
        decision_event = Event(
            author="application",
            actions=EventActions(state_delta={
                "analyst_decision_input": {
                    "analyst_id": analyst_id,
                    "decision": decision,
                    "rationale": rationale,
                }}))
        await session_service.append_event(session=session, event=decision_event)
        return await _run_pipeline(review_coordinator, session_service,
                                   session_id, "Apply analyst decision.")

    return asyncio.run(_go())
