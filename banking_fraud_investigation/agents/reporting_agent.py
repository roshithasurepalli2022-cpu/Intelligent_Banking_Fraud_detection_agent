"""agents/reporting_agent.py - Agent 5: Reporting & Recommendation.

Responsibilities (from the spec):
    - Combine outputs from all previous agents into ONE normalized report.
    - Assign an explainable review priority.
    - Recommend an investigation route grounded in retrieved policy text.
    - Include evidence IDs and policy citations.
    - Indicate missing/unavailable evidence.
    - Always set human_review_required=True - this agent can never decide
      fraud, and it can never close a case.

Routing rules implement the fictional policies:
    FT-POL-DISP  v2.3 sec3  - general routing ladder
    FT-POL-DUP   v1.4 sec3  - duplicate_resolution_queue
    FT-POL-SUSP  v1.1 sec3  - fraud_desk_escalation for scam markers
    FT-POL-UNAUTH v1.2 sec4 - priority when high OR >=2 medium indicators

How it connects: called by both orchestration workflows; the report dict
is what the API stores and what the analyst reviews.
"""

from datetime import datetime, timezone

from pydantic import BaseModel

SCHEMA_VERSION = "1.0"  # bump if the report shape changes (parity tests rely on it)

# The only routes this system may recommend.
ROUTE_REQUEST_INFO = "request_additional_information"
ROUTE_STANDARD = "standard_review_queue"
ROUTE_PRIORITY = "priority_review_queue"
ROUTE_DUPLICATE = "duplicate_resolution_queue"
ROUTE_FRAUD_DESK = "fraud_desk_escalation"


class InvestigationReport(BaseModel):
    """The normalized output schema BOTH orchestration frameworks produce."""

    report_id: str
    schema_version: str
    case_id: str | None
    generated_at: str
    complaint: dict
    evidence: dict
    risk: dict
    policy: dict
    recommendation: dict
    human_review_required: bool
    fraud_determination: str
    status: str
    report_validation: dict = {}


def determine_route(intake: dict, risk: dict) -> tuple[str, list[str]]:
    """Choose the investigation route from indicators + case completeness.

    Returns (route_name, reasons[]) - reasons are plain-English so the
    rationale can explain the choice to an analyst.
    """
    codes = [i["code"] for i in risk.get("indicators", [])]
    severities = [i["severity"] for i in risk.get("indicators", [])]
    allegation = intake.get("allegation_type")

    # DISP sec2/sec3: can't investigate what's incomplete or unfetchable.
    if intake.get("missing_information"):
        return ROUTE_REQUEST_INFO, [
            f"required intake fields missing: {', '.join(intake['missing_information'])}"]
    if risk.get("unavailable_evidence") or "transaction_record" in risk.get("missing_evidence", []):
        gaps = risk.get("unavailable_evidence", []) + risk.get("missing_evidence", [])
        return ROUTE_REQUEST_INFO, [
            f"required evidence unavailable or missing: {', '.join(gaps)}"]

    # DUP sec3: a verified matching pair goes to the duplicate queue.
    if allegation == "duplicate_payment":
        if "possible_duplicate_pair" in codes:
            return ROUTE_DUPLICATE, [
                "matching same-merchant/same-amount charge pair found (FT-POL-DUP sec2 criteria met)"]
        return ROUTE_STANDARD, ["alleged duplicate could not be matched to another transaction"]

    # SUSP sec3: flagged beneficiary + timing or weak auth -> scam escalation.
    if (allegation == "suspicious_payment" and "suspicious_beneficiary_name" in codes
            and ("unusual_hours" in codes or "weak_authentication" in codes)):
        return ROUTE_FRAUD_DESK, [
            "social-engineering markers: flagged beneficiary name combined with "
            "unusual timing or weak authentication"]

    high = severities.count("high")
    medium = severities.count("medium")

    if allegation == "unauthorized_payment":
        # UNAUTH sec4: high OR >=2 medium -> priority.
        if high >= 1 or medium >= 2:
            return ROUTE_PRIORITY, [
                f"unauthorized claim with {high} high and {medium} medium indicator(s) "
                f"(FT-POL-UNAUTH sec4 threshold met)"]
        return ROUTE_STANDARD, ["unauthorized claim below the priority threshold"]

    # DISP sec3 general ladder for any other allegation.
    if high >= 1 or medium >= 1:
        return ROUTE_PRIORITY, [
            f"{high} high and {medium} medium indicator(s) present (FT-POL-DISP sec3)"]
    return ROUTE_STANDARD, ["no medium or high indicators present"]


def review_priority_for_route(route: str) -> str:
    """Map a route to a human-readable review priority."""
    return {
        ROUTE_FRAUD_DESK: "urgent",
        ROUTE_PRIORITY: "elevated",
        ROUTE_DUPLICATE: "elevated",
        ROUTE_STANDARD: "routine",
        ROUTE_REQUEST_INFO: "routine",
    }[route]


def select_supporting_citations(route: str, citations: list[dict]) -> list[dict]:
    """Pick the retrieved passages that actually ground this route choice:
    passages whose text names the route, or whose section covers routing.
    Never invents citations - it only selects among retrieved ones.
    """
    supporting = [
        p for p in citations
        if route in p["text"] or "routing" in p["citation"]["section"].lower()
    ]
    return supporting or citations[:1]


def build_rationale(route: str, reasons: list[str], intake: dict,
                    risk: dict, policy: dict) -> str:
    """Compose the human-readable explanation an analyst will read."""
    top = "; ".join(i["code"] for i in risk.get("indicators", [])[:4]) or "none"
    lines = [
        f"Recommended route: {route}.",
        f"Allegation: {intake.get('allegation_type')}. Indicators observed: {top}.",
        "Reasons: " + "; ".join(reasons) + ".",
    ]
    if policy.get("status") == "ok" and policy.get("citations"):
        docs = sorted({f"{p['citation']['document_id']} v{p['citation']['version']}"
                       for p in policy["citations"]})
        lines.append(f"Grounded in retrieved policy: {', '.join(docs)}.")
    else:
        lines.append(f"Policy evidence unavailable ({policy.get('abstention_reason')}); "
                     f"route based on indicator rules only.")
    lines.append("This is advisory only - no fraud determination was made.")
    return " ".join(lines)


def generate_report(intake: dict, evidence: dict, risk: dict, policy: dict) -> dict:
    """Assemble the normalized investigation report.

    Inputs:  the four upstream agent outputs.
    Output:  InvestigationReport as a dict - the schema both LangGraph and
             Google ADK must produce identically (parity-tested).
    """
    route, reasons = determine_route(intake, risk)
    citations = policy.get("citations", [])
    supporting = select_supporting_citations(route, citations)

    report = {
        "report_id": f"RPT-{intake.get('case_id') or 'UNKNOWN'}",
        "schema_version": SCHEMA_VERSION,
        "case_id": intake.get("case_id"),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "complaint": {
            "case_id": intake.get("case_id"),
            "customer_id": intake.get("customer_id"),
            "transaction_id": intake.get("transaction_id"),
            "allegation_type": intake.get("allegation_type"),
            "summary": intake.get("summary"),
            "missing_information": intake.get("missing_information", []),
            "validation_flags": intake.get("validation", {}).get("flags", []),
            "injection_screening": intake.get("injection_screening", {}),
        },
        "evidence": {
            "transaction": evidence.get("transaction"),
            "device": evidence.get("device"),
            "authentication": evidence.get("authentication"),
            "customer_history": risk.get("customer_history"),
            "evidence_ids": risk.get("evidence_ids", []),
        },
        "risk": {
            "indicators": risk.get("indicators", []),
            "contradictions": risk.get("contradictions", []),
            "unavailable_evidence": risk.get("unavailable_evidence", []),
            "missing_evidence": risk.get("missing_evidence", []),
        },
        "policy": {
            "status": policy.get("status"),
            "citations": citations,
            "abstention_reason": policy.get("abstention_reason"),
        },
        "recommendation": {
            "route": route,
            "review_priority": review_priority_for_route(route),
            "rationale": build_rationale(route, reasons, intake, risk, policy),
            "policy_citations_used": [p["citation"]["chunk_id"] for p in supporting],
            "evidence_ids": risk.get("evidence_ids", []),
            "missing_evidence": risk.get("missing_evidence", [])
                                + risk.get("unavailable_evidence", []),
        },
        # Hard-coded governance fields - always advisory, always gated.
        "human_review_required": True,
        "fraud_determination": "not_made",
        "status": "awaiting_analyst_review",
        "report_validation": {"schema_valid": True, "errors": []},
    }

    # Final safety check: the report must satisfy its own schema.
    try:
        return InvestigationReport(**report).model_dump()
    except Exception as exc:  # never let a malformed report out unmarked
        report["report_validation"] = {"schema_valid": False, "errors": [str(exc)]}
        return report
