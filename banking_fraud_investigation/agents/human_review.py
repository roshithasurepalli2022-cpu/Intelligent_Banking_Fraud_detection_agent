"""agents/human_review.py - Agent 6: Human Review & Compliance Control.

Responsibilities (from the spec):
    - Record an authenticated analyst's approve/reject decision.
    - Require a decision rationale - the gate is ENFORCED, not optional.
    - Record reviewer identity and decision timestamp.
    - Produce the final case routing and audit-event payload.

This module is framework-independent so BOTH orchestration versions
(LangGraph interrupt, Google ADK approval gate) use identical rules.

How it connects: called by the human-review node in each workflow and by
api/routes.py; the returned record feeds audit/audit_service.py.
"""

from datetime import datetime, timezone

VALID_DECISIONS = {"approve", "reject"}


def apply_analyst_decision(report: dict, analyst_id: str, decision: str,
                           rationale: str) -> dict:
    """Validate and record the analyst's disposition of an AI recommendation.

    Inputs:
        report     - the InvestigationReport dict being reviewed.
        analyst_id - identity of the authenticated analyst (required).
        decision   - "approve" or "reject" (required).
        rationale  - written reason (required, non-blank).
    Output: decision record dict:
        {analyst_id, decision, rationale, decided_at, report_id,
         recommended_route, final_routing, audit_event}
    Raises ValueError on ANY missing/invalid input - callers must not
    continue the workflow when this fails; the gate is enforced.

    Approve -> recommended route takes effect.
    Reject  -> case goes to "returned_for_reassessment" (never silently
               re-routed or closed).
    """
    if not analyst_id or not str(analyst_id).strip():
        raise ValueError("analyst_id is required - only an authenticated analyst may decide.")
    if decision not in VALID_DECISIONS:
        raise ValueError(f"decision must be one of {sorted(VALID_DECISIONS)}, got {decision!r}.")
    if not rationale or not str(rationale).strip():
        raise ValueError("A written rationale is mandatory for every analyst decision.")

    recommended = report.get("recommendation", {}).get("route")
    final_routing = recommended if decision == "approve" else "returned_for_reassessment"

    return {
        "analyst_id": analyst_id.strip(),
        "decision": decision,
        "rationale": rationale.strip(),
        "decided_at": datetime.now(timezone.utc).isoformat(),
        "report_id": report.get("report_id"),
        "recommended_route": recommended,
        "final_routing": final_routing,
        "audit_event": "analyst_decision",
    }
