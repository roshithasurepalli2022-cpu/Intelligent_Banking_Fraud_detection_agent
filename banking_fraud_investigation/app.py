"""app.py - Streamlit dashboard for FinTrust fraud investigations.

Run with:   streamlit run app.py      (needs the API: uvicorn main:app)

Six screens (sidebar navigation):
    1. Submit Complaint     4. AI Investigation Report
    2. Case Details         5. Analyst Review
    3. Investigation        6. Audit History

The UI is deliberately thin: it only calls the REST API - validation,
security, workflows and persistence all live server-side.
"""

import requests
import streamlit as st

import config

API_URL = "http://localhost:8000"
TIMEOUT = 90  # seconds - investigations take a few seconds

# Demo sign-in: pick a role -> use its dev token from .env (via config).
ROLE_TOKENS = {
    "Analyst (analyst-01)": list(config.API_TOKENS.keys())[0],
    "Viewer (viewer-01)": list(config.API_TOKENS.keys())[1],
}

SCREENS = ["1. Submit Complaint", "2. Case Details", "3. Investigation Dashboard",
           "4. AI Investigation Report", "5. Analyst Review", "6. Audit History"]

SEVERITY_ICON = {"high": "🔴", "medium": "🟠", "low": "🟡"}
EVENT_ICON = {"case_created": "📄", "investigation_started": "🔍",
              "evidence_collected": "📦", "policy_retrieved": "📚",
              "ai_recommendation_generated": "🤖", "analyst_decision": "✅"}


def headers() -> dict:
    """Auth header built from the role chosen in the sidebar."""
    return {"Authorization": f"Bearer {st.session_state.token}"}


def call_api(method: str, path: str, **kwargs):
    """One place for API calls: returns (ok, payload_or_detail)."""
    try:
        resp = requests.request(method, f"{API_URL}{path}",
                                headers=headers(), timeout=TIMEOUT, **kwargs)
    except requests.ConnectionError:
        return False, "Cannot reach the API. Start it with: uvicorn main:app"
    if resp.status_code >= 400:
        return False, resp.json().get("detail", resp.text)
    return True, resp.json()


def current_case_input(key: str) -> str:
    """Case-ID text box pre-filled with the case we last worked on."""
    return st.text_input("Case ID", key=key,
                         value=st.session_state.get("case_id", "BFS-FRD-1001"))


def _fmt(value) -> str:
    """Human-friendly rendering of a single field value."""
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, (int, float)):
        return f"{value:,}"
    if isinstance(value, list):
        return ", ".join(str(v) for v in value) or "—"
    return str(value)


def show_record(record: dict | None, skip: tuple = ()) -> None:
    """Render a record dict as readable '**Label:** value' lines."""
    if not record:
        st.warning("Record not available.")
        return
    for key, value in record.items():
        if key in skip:
            continue
        label = key.replace("_", " ").title()
        if isinstance(value, list) and value and isinstance(value[0], dict):
            st.markdown(f"**{label}:**")
            st.dataframe(value, use_container_width=True)
        else:
            st.markdown(f"**{label}:** {_fmt(value)}")


def evidence_card(title: str, record: dict | None) -> None:
    """One evidence record: title, evidence-ID caption, formatted fields."""
    st.markdown(f"##### {title}")
    if record:
        st.caption(f"Evidence ID: `{record.get('evidence_id', '—')}`")
    show_record(record, skip=("evidence_id",))


def recommendation_banner(report: dict) -> None:
    """The recommendation block every screen reuses."""
    rec = report["recommendation"]
    col1, col2, col3 = st.columns(3)
    col1.metric("Recommended route", rec["route"].replace("_", " ").title())
    col2.metric("Review priority", rec["review_priority"].upper())
    col3.metric("Human review", "REQUIRED")
    with st.container(border=True):
        st.markdown("**Why this route was recommended**")
        st.write(rec["rationale"])


# ----------------------------- SCREEN 1 -----------------------------
def screen_submit_complaint():
    st.header("Submit Complaint")
    st.caption("Create a new dispute case. All data is fictional training data.")
    with st.form("complaint_form"):
        case_id = st.text_input("Case ID", value="BFS-FRD-1001")
        customer_id = st.text_input("Customer ID", value="CUST-1024")
        transaction_id = st.text_input("Transaction ID", value="TXN-98765")
        allegation = st.selectbox(
            "Allegation type",
            ["unauthorized_payment", "duplicate_payment", "suspicious_payment"])
        complaint = st.text_area(
            "Complaint description",
            value="I did not make a Rs.45,000 online card payment to QuickCart "
                  "Electronics on 10 December. I was in Bengaluru all day, but "
                  "the app shows this purchase happened from Mumbai on a device "
                  "I do not own. Please investigate.", height=140)
        submitted = st.form_submit_button("Submit complaint")
    if submitted:
        ok, payload = call_api("POST", "/cases", json={
            "case_id": case_id, "customer_id": customer_id,
            "transaction_id": transaction_id, "allegation_type": allegation,
            "complaint_text": complaint})
        if ok:
            st.session_state.case_id = case_id
            st.success(f"Case {case_id} created.")
            show_record(payload)
        else:
            st.error(payload)


# ----------------------------- SCREEN 2 -----------------------------
def screen_case_details():
    st.header("Case Details")
    case_id = current_case_input("case_details_id")
    if not st.button("Load case"):
        return
    ok, case = call_api("GET", f"/cases/{case_id}")
    if not ok:
        st.error(case)
        return
    st.session_state.case_id = case_id

    col1, col2, col3 = st.columns(3)
    col1.metric("Case", case["case_id"])
    col2.metric("Status", case["status"].replace("_", " ").title())
    col3.metric("Allegation", case["allegation_type"].replace("_", " ").title())

    left, right = st.columns(2)
    with left:
        st.subheader("Customer information")
        st.markdown(f"**Customer ID:** {case['customer_id']}")
        st.markdown(f"**Reported location:** {_fmt(case.get('reported_location'))}")
        st.markdown(f"**Case opened by:** {case['created_by']}")
        st.markdown(f"**Opened at:** {case['created_at'][:19].replace('T', ' ')}")
    with right:
        st.subheader("Transaction information")
        st.markdown(f"**Transaction ID:** {case['transaction_id']}")

    st.subheader("Complaint summary")
    st.info(case["complaint_text"])


# ----------------------------- SCREEN 3 -----------------------------
def screen_investigation_dashboard():
    st.header("Investigation Dashboard")
    case_id = current_case_input("dash_case_id")
    framework = st.radio("Orchestration framework", ["langgraph", "adk"],
                         horizontal=True)
    use_llm = st.checkbox("Use Gemini for intake/summary (off = deterministic)",
                          value=True)
    if st.button("Run investigation", type="primary"):
        with st.spinner("Agents collecting evidence and retrieving policies..."):
            ok, payload = call_api("POST", f"/cases/{case_id}/investigate",
                                   json={"framework": framework, "use_llm": use_llm})
        if ok:
            st.session_state.case_id = case_id
            st.success(f"Report generated via {framework} — awaiting analyst review.")
        else:
            st.error(payload)

    ok, result = call_api("GET", f"/cases/{case_id}/investigation")
    if not ok:
        st.info("No investigation stored yet for this case.")
        return
    report, ev = result["report"], result["report"]["evidence"]

    st.subheader("AI recommendation")
    recommendation_banner(report)

    st.subheader("Evidence collected")
    with st.container(border=True):
        evidence_card("Transaction", ev.get("transaction"))
    col1, col2 = st.columns(2)
    with col1:
        with st.container(border=True):
            evidence_card("Device recognition", ev.get("device"))
    with col2:
        with st.container(border=True):
            evidence_card("Authentication", ev.get("authentication"))
    with st.container(border=True):
        evidence_card("Customer history", ev.get("customer_history"))

    st.subheader("Risk indicators")
    indicators = report["risk"]["indicators"]
    if not indicators:
        st.write("No risk indicators detected.")
    for i in indicators:
        icon = SEVERITY_ICON.get(i["severity"], "⚪")
        st.markdown(f"{icon} **{i['code'].replace('_', ' ').title()}** "
                    f"({i['severity']}) — {i['detail']}  ")
        st.caption(f"Evidence: {', '.join(i['evidence_ids'])}")
    if report["risk"]["contradictions"]:
        st.warning("**Contradictions:** " + "; ".join(report["risk"]["contradictions"]))
    gaps = report["risk"]["unavailable_evidence"] + report["risk"]["missing_evidence"]
    if gaps:
        st.warning("**Missing / unavailable evidence:** " + ", ".join(gaps))

    st.subheader("Policy citations")
    if report["policy"]["status"] == "ok":
        for p in report["policy"]["citations"]:
            c = p["citation"]
            with st.expander(f"{c['document_id']} v{c['version']} "
                             f"(effective {c['effective_date']}) — {c['section']}"):
                st.write(p["text"])
                st.caption(f"Chunk `{c['chunk_id']}` · relevance distance {p['distance']}")
    else:
        st.info(f"Policy retrieval: {report['policy']['status']} — "
                f"{report['policy']['abstention_reason']}")


# ----------------------------- SCREEN 4 -----------------------------
def screen_ai_report():
    st.header("AI Investigation Report")
    case_id = current_case_input("report_case_id")
    ok, result = call_api("GET", f"/cases/{case_id}/investigation")
    if not ok:
        st.info("Run an investigation first (Screen 3).")
        return
    report, rec = result["report"], result["report"]["recommendation"]

    recommendation_banner(report)

    st.subheader("Investigation summary")
    st.write(report["complaint"]["summary"])

    left, right = st.columns(2)
    with left:
        st.subheader("Supporting evidence")
        for eid in rec["evidence_ids"]:
            st.markdown(f"- `{eid}`")
        st.subheader("Policy citations used")
        for cid_ in rec["policy_citations_used"]:
            st.markdown(f"- `{cid_}`")
    with right:
        st.subheader("Missing / unavailable information")
        gaps = rec["missing_evidence"] + report["complaint"]["missing_information"]
        if gaps:
            for g in gaps:
                st.markdown(f"- {g}")
        else:
            st.write("None — file is complete.")
        st.subheader("Complaint screening")
        screening = report["complaint"]["injection_screening"]
        if screening["suspicious"]:
            st.warning(f"Possible prompt-injection text: {screening['patterns_matched']}")
        else:
            st.write("No injection patterns detected.")

    st.caption(f"Status: {report['status']} · fraud_determination: "
               f"{report['fraud_determination']} · schema v{report['schema_version']} · "
               f"generated {report['generated_at'][:19].replace('T', ' ')}")


# ----------------------------- SCREEN 5 -----------------------------
def screen_analyst_review():
    st.header("Analyst Review")
    case_id = current_case_input("review_case_id")
    ok, result = call_api("GET", f"/cases/{case_id}/investigation")
    if not ok:
        st.info("Run an investigation first (Screen 3).")
        return
    recommendation_banner(result["report"])

    # If a decision already exists, show it read-only (never silently replaced).
    ok_d, decision = call_api("GET", f"/cases/{case_id}/decision")
    if ok_d:
        st.subheader("Recorded decision")
        icon = "✅" if decision["decision"] == "approve" else "❌"
        st.success(f"{icon} **{decision['decision'].upper()}D** by "
                   f"**{decision['analyst_id']}** at "
                   f"{decision['decided_at'][:19].replace('T', ' ')}")
        st.markdown(f"**Rationale:** {decision['rationale']}")
        st.markdown(f"**Final routing:** `{decision['final_routing']}`")
        return

    if st.session_state.role.startswith("Viewer"):
        st.error("You are signed in as Viewer. Only an Analyst may decide.")
        return
    with st.form("decision_form"):
        decision = st.radio("Decision", ["approve", "reject"], horizontal=True)
        rationale = st.text_area("Rationale (mandatory)", height=100)
        if st.form_submit_button("Submit decision"):
            ok, payload = call_api("POST", f"/cases/{case_id}/decision",
                                   json={"decision": decision, "rationale": rationale})
            if ok:
                d = payload["analyst_decision"]
                st.success(f"{d['decision'].upper()}D by {d['analyst_id']} → "
                           f"final routing: {d['final_routing']}")
            else:
                st.error(payload)


# ----------------------------- SCREEN 6 -----------------------------
def screen_audit_history():
    st.header("Audit History")
    case_id = current_case_input("audit_case_id")
    if not st.button("Load audit trail"):
        return
    ok, payload = call_api("GET", f"/cases/{case_id}/audit")
    if not ok:
        st.error(payload)
        return
    if not payload["events"]:
        st.info("No events yet.")
        return
    for e in payload["events"]:
        icon = EVENT_ICON.get(e["event_type"], "•")
        when = e["created_at"][:19].replace("T", " ")
        st.markdown(f"{icon} `{when}` — **{e['event_type'].replace('_', ' ')}** "
                    f"by *{e['actor']}* (event #{e['id']})")
        if e.get("details"):
            st.caption(" · ".join(f"{k}: {v}" for k, v in e["details"].items()))


# ----------------------------- APP SHELL -----------------------------
def main():
    st.set_page_config(page_title="FinTrust Fraud Investigation", layout="wide")
    st.title("FinTrust Bank — AI Fraud Investigation Assistant")
    st.caption("Advisory AI only — an authorized analyst always makes the final "
               "routing decision. Fictional training data.")

    with st.sidebar:
        st.subheader("Sign in")
        st.session_state.role = st.selectbox("Role", list(ROLE_TOKENS))
        st.session_state.token = ROLE_TOKENS[st.session_state.role]
        st.divider()
        screen = st.radio("Screen", SCREENS)

    {
        SCREENS[0]: screen_submit_complaint,
        SCREENS[1]: screen_case_details,
        SCREENS[2]: screen_investigation_dashboard,
        SCREENS[3]: screen_ai_report,
        SCREENS[4]: screen_analyst_review,
        SCREENS[5]: screen_audit_history,
    }[screen]()


main()
