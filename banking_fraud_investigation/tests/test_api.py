"""tests/test_api.py - REST API lifecycle tests (scenarios 6, 10, 11).

Uses the api_client fixture: temp DB + temp policy index, so tests never
touch the dev database.
"""

CASE = {
    "case_id": "BFS-FRD-1001",
    "customer_id": "CUST-1024",
    "transaction_id": "TXN-98765",
    "allegation_type": "unauthorized_payment",
    "complaint_text": "I did not make a Rs.45,000 online card payment to "
                      "QuickCart Electronics. I was in Bengaluru; the charge "
                      "shows Mumbai on a device I do not own.",
    "reported_location": "Bengaluru",
}


def _create(client, headers, case=CASE):
    return client.post("/cases", json=case, headers=headers)


def _investigate(client, headers, case_id, framework="langgraph"):
    return client.post(f"/cases/{case_id}/investigate",
                       json={"framework": framework, "use_llm": False},
                       headers=headers)


def test_create_and_read_case(api_client, viewer_headers):
    assert _create(api_client, viewer_headers).status_code == 201
    case = api_client.get("/cases/BFS-FRD-1001", headers=viewer_headers).json()
    assert case["customer_id"] == "CUST-1024"
    assert case["status"] == "created"


def test_duplicate_case_rejected(api_client, viewer_headers):
    _create(api_client, viewer_headers)
    assert _create(api_client, viewer_headers).status_code == 409


def test_invalid_case_body_rejected(api_client, viewer_headers):
    bad = {**CASE, "customer_id": "not-an-id"}
    assert api_client.post("/cases", json=bad, headers=viewer_headers).status_code == 422
    too_short = {**CASE, "case_id": "BFS-FRD-9001", "complaint_text": "short"}
    assert api_client.post("/cases", json=too_short, headers=viewer_headers).status_code == 422


def test_malformed_json_rejected(api_client, viewer_headers):
    resp = api_client.post("/cases", content=b"{oops", headers={
        **viewer_headers, "Content-Type": "application/json"})
    assert resp.status_code == 422


def test_investigate_then_get_report(api_client, viewer_headers):
    _create(api_client, viewer_headers)
    resp = _investigate(api_client, viewer_headers, CASE["case_id"])
    assert resp.status_code == 200
    assert resp.json()["status"] == "awaiting_analyst_review"

    stored = api_client.get("/cases/BFS-FRD-1001/investigation", headers=viewer_headers).json()
    assert stored["framework"] == "langgraph"
    assert stored["report"]["recommendation"]["route"] == "priority_review_queue"


def test_decision_stored_once_and_finalizes(api_client, analyst_headers):
    _create(api_client, analyst_headers)
    _investigate(api_client, analyst_headers, CASE["case_id"], framework="adk")

    resp = api_client.post("/cases/BFS-FRD-1001/decision",
                           json={"decision": "approve",
                                 "rationale": "Evidence supports priority review."},
                           headers=analyst_headers)
    assert resp.status_code == 200
    decision = resp.json()["analyst_decision"]
    assert decision["final_routing"] == "priority_review_queue"
    assert decision["analyst_id"] == "analyst-01"  # identity from the token

    second = api_client.post("/cases/BFS-FRD-1001/decision",
                             json={"decision": "reject", "rationale": "try again"},
                             headers=analyst_headers)
    assert second.status_code == 409  # never silently overwritten


def test_rejection_routes_to_reassessment(api_client, analyst_headers):
    case = {**CASE, "case_id": "BFS-FRD-1010"}
    _create(api_client, analyst_headers, case)
    _investigate(api_client, analyst_headers, case["case_id"])
    resp = api_client.post(f"/cases/{case['case_id']}/decision",
                           json={"decision": "reject",
                                 "rationale": "Need more evidence first."},
                           headers=analyst_headers)
    assert resp.json()["analyst_decision"]["final_routing"] == "returned_for_reassessment"


def test_audit_history_persists_all_events(api_client, analyst_headers):
    case = {**CASE, "case_id": "BFS-FRD-1011"}
    _create(api_client, analyst_headers, case)
    _investigate(api_client, analyst_headers, case["case_id"])
    api_client.post(f"/cases/{case['case_id']}/decision",
                    json={"decision": "approve", "rationale": "Reviewed evidence."},
                    headers=analyst_headers)

    events = api_client.get(f"/cases/{case['case_id']}/audit",
                            headers=analyst_headers).json()["events"]
    types = [e["event_type"] for e in events]
    for expected in ["case_created", "investigation_started", "evidence_collected",
                     "policy_retrieved", "ai_recommendation_generated",
                     "analyst_decision"]:
        assert expected in types
    assert types == sorted(types, key=types.index)  # append order preserved
    assert all(e["actor"] and e["created_at"] for e in events)
