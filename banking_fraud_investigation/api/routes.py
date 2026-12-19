"""api/routes.py - REST endpoints for the investigation lifecycle.

    POST /cases                         create a dispute case
    GET  /cases/{id}                    case details
    POST /cases/{id}/investigate        run AI investigation -> pauses at review
    GET  /cases/{id}/investigation      stored investigation report
    POST /cases/{id}/decision           analyst approve/reject (enforced gate)
    GET  /cases/{id}/audit              append-only audit history

Every write also appends an audit event. Paused workflow handles live in
_ACTIVE_RUNS (in-memory - fine for a single-process dev server).

How it connects: uses orchestration/* (either framework), database/db.py,
audit/audit_service.py; mounted by main.py.
"""

from fastapi import APIRouter, Depends, HTTPException

from api.schemas import (AnalystDecisionRequest, ComplaintCreateRequest,
                         InvestigateRequest)
from api.security import get_current_user, require_analyst
from audit.audit_service import get_audit_history, record_audit_event
from database import db
from orchestration import google_adk_workflow as adk_wf
from orchestration import langgraph_workflow as lg_wf

router = APIRouter()

# case_id -> {"framework": str, "run": workflow handle (paused state)}
_ACTIVE_RUNS: dict[str, dict] = {}


def _case_or_404(case_id: str) -> dict:
    """Fetch a case or raise a clean 404."""
    case = db.get_case(case_id)
    if not case:
        raise HTTPException(status_code=404, detail=f"Case '{case_id}' not found.")
    return case


@router.post("/cases", status_code=201, tags=["Cases"],
             summary="Create a dispute case")
def create_case(body: ComplaintCreateRequest,
                user: dict = Depends(get_current_user)):
    """Register a customer complaint as a new case (audited)."""
    try:
        case = db.create_case(body.model_dump(), created_by=user["user_id"])
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    record_audit_event(case["case_id"], "case_created", user["user_id"],
                       {"allegation_type": case["allegation_type"]})
    return case


@router.get("/cases/{case_id}", tags=["Cases"], summary="Get case details")
def read_case(case_id: str, user: dict = Depends(get_current_user)):
    return _case_or_404(case_id)


@router.post("/cases/{case_id}/investigate", tags=["Investigation"],
             summary="Run the AI investigation (pauses at human review)")
def start_investigation(case_id: str, body: InvestigateRequest,
                        user: dict = Depends(get_current_user)):
    """Run the chosen runtime to the human-review gate, persist the report
    and its evidence records, then wait for an analyst decision."""
    case = _case_or_404(case_id)
    if db.get_analyst_decision(case_id):
        raise HTTPException(status_code=409, detail="Case already decided.")

    complaint_input = {**case, "use_llm": body.use_llm}
    record_audit_event(case_id, "investigation_started", user["user_id"],
                       {"framework": body.framework})

    if body.framework == "langgraph":
        run = lg_wf.start_investigation(complaint_input)
    else:
        run = adk_wf.start_investigation(complaint_input)
    _ACTIVE_RUNS[case_id] = {"framework": body.framework, "run": run}

    report = run["state"].get("report") or {}
    if not report:
        raise HTTPException(status_code=500,
                            detail=f"Investigation produced no report: {run['state'].get('errors')}")

    db.save_investigation_result(case_id, body.framework, report, report["status"])
    n_ev = db.save_evidence_records(case_id, report.get("evidence", {}))
    recommendation = report.get("recommendation", {})
    record_audit_event(case_id, "evidence_collected", "system",
                       {"evidence_ids": recommendation.get("evidence_ids"),
                        "records_stored": n_ev})
    record_audit_event(case_id, "policy_retrieved", "system",
                       {"status": report.get("policy", {}).get("status"),
                        "abstention_reason": report.get("policy", {}).get("abstention_reason")})
    record_audit_event(case_id, "ai_recommendation_generated", "system",
                       {"route": recommendation.get("route"),
                        "review_priority": recommendation.get("review_priority"),
                        "citations": recommendation.get("policy_citations_used")})
    db.update_case_status(case_id, "awaiting_analyst_review")
    return {"case_id": case_id, "framework": body.framework,
            "status": "awaiting_analyst_review", "awaiting": run["awaiting"],
            "report": report}


@router.get("/cases/{case_id}/investigation", tags=["Investigation"],
            summary="Get the stored investigation report")
def read_investigation(case_id: str, user: dict = Depends(get_current_user)):
    result = db.get_investigation_result(case_id)
    if not result:
        raise HTTPException(status_code=404,
                            detail=f"No investigation found for '{case_id}'.")
    return result


@router.post("/cases/{case_id}/decision", tags=["Human Review"],
             summary="Approve or reject the recommended routing (analyst only)")
def submit_decision(case_id: str, body: AnalystDecisionRequest,
                    user: dict = Depends(require_analyst)):
    """The enforced human gate: resumes the paused workflow, records the
    decision (identity from the auth token) and audits it."""
    _case_or_404(case_id)
    if db.get_analyst_decision(case_id):
        raise HTTPException(status_code=409,
                            detail="A decision already exists for this case.")
    entry = _ACTIVE_RUNS.get(case_id)
    if not entry:
        raise HTTPException(status_code=409,
                            detail="No investigation is awaiting review for this case.")

    try:
        if entry["framework"] == "langgraph":
            final = lg_wf.resume_with_decision(
                entry["run"]["graph"], entry["run"]["config"],
                user["user_id"], body.decision, body.rationale)
        else:
            final = adk_wf.resume_with_decision(
                entry["run"], user["user_id"], body.decision, body.rationale)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    record = final.get("analyst_decision")
    if not record:  # e.g. ADK gate caught an invalid decision
        raise HTTPException(status_code=422,
                            detail=f"Decision rejected: {final.get('errors')}")

    db.save_analyst_decision(case_id, record)
    db.update_case_status(case_id, final.get("final_status", "decided"))
    record_audit_event(case_id, "analyst_decision", user["user_id"],
                       {"decision": record["decision"],
                        "final_routing": record["final_routing"],
                        "framework": entry["framework"]})
    del _ACTIVE_RUNS[case_id]
    return {"case_id": case_id, "analyst_decision": record,
            "final_status": final.get("final_status")}


@router.get("/cases/{case_id}/decision", tags=["Human Review"],
            summary="Get the recorded analyst decision")
def read_decision(case_id: str, user: dict = Depends(get_current_user)):
    """Return the stored analyst decision (404 while undecided)."""
    _case_or_404(case_id)
    decision = db.get_analyst_decision(case_id)
    if not decision:
        raise HTTPException(status_code=404,
                            detail=f"No decision recorded for '{case_id}'.")
    return decision


@router.get("/cases/{case_id}/audit", tags=["Audit"],
            summary="Get the append-only audit history")
def read_audit(case_id: str, user: dict = Depends(get_current_user)):
    _case_or_404(case_id)
    return {"case_id": case_id, "events": get_audit_history(case_id)}
