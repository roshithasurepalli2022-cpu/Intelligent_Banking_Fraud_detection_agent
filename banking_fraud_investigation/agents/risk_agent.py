"""agents/risk_agent.py - Agent 3: Risk Indicator & Customer History.

Responsibilities (from the spec):
    - Compare customer-reported and transaction-associated locations.
    - Identify unrecognized devices.
    - Check previous dispute history.
    - Identify contradictions and unavailable evidence.
    - NEVER make a final fraud determination.

Every indicator is a small, explainable rule that returns evidence IDs -
an analyst can always see WHY something was flagged and from which record.

How it connects: takes Agent 1 + Agent 2 outputs, calls the customer
history tool, and feeds agents/reporting_agent.py.
"""

from datetime import datetime

from tools.common import load_synthetic_data
from tools.customer_history_tools import get_customer_dispute_history

# Thresholds are simple constants so analysts can read and adjust them.
HIGH_AMOUNT_THRESHOLD = 100_000
MEDIUM_AMOUNT_THRESHOLD = 50_000
UNUSUAL_HOURS = range(0, 6)  # midnight - 5:59 AM
DUPLICATE_WINDOW_MINUTES = 15
# Words typical of scam beneficiaries (social-engineering red flag).
SUSPICIOUS_BENEFICIARY_WORDS = ["prize", "lottery", "winner", "claim", "reward", "lucky"]


def _indicator(code, severity, detail, evidence_ids):
    """Build one indicator dict - the standard shape the report consumes."""
    return {"code": code, "severity": severity, "detail": detail,
            "evidence_ids": evidence_ids}


def check_location_mismatch(reported_location, txn) -> dict | None:
    """Flag when the customer's location differs from the transaction's.

    A mismatch is an INDICATOR, not proof - people travel and use VPNs.
    """
    associated = (txn or {}).get("associated_location")
    if reported_location and associated and reported_location.lower() != associated.lower():
        return _indicator(
            "location_mismatch", "high",
            f"Customer-reported location '{reported_location}' differs from "
            f"transaction-associated location '{associated}'.",
            [txn["evidence_id"]])
    return None


def check_device_recognition(device) -> dict | None:
    """Flag transactions made from a device the bank has never seen."""
    if device and device.get("recognized") is False:
        return _indicator(
            "unrecognized_device", "medium",
            f"Device '{device.get('device_id')}' is not recognized for this customer.",
            [device["evidence_id"]])
    return None


def check_authentication(auth) -> list[dict]:
    """Flag pending/unconfirmed auth evidence and weak auth methods."""
    out = []
    if not auth:
        return out
    if not auth.get("auth_confirmed"):
        out.append(_indicator(
            "authentication_not_confirmed", "medium",
            f"Authentication evidence status is '{auth.get('authentication_status')}'.",
            [auth["evidence_id"]]))
    if auth.get("method") == "password_only" or auth.get("otp_verified") is False:
        out.append(_indicator(
            "weak_authentication", "low",
            f"Session used '{auth.get('method')}' without a verified second factor.",
            [auth["evidence_id"]]))
    return out


def check_amount(txn) -> dict | None:
    """Flag unusually large amounts (higher analyst scrutiny)."""
    amount = (txn or {}).get("amount") or 0
    if amount >= HIGH_AMOUNT_THRESHOLD:
        sev, label = "medium", "high"
    elif amount >= MEDIUM_AMOUNT_THRESHOLD:
        sev, label = "low", "elevated"
    else:
        return None
    return _indicator(f"{label}_amount", sev,
                      f"Transaction amount is {txn['currency']} {amount:,}.",
                      [txn["evidence_id"]])


def check_unusual_time(txn) -> dict | None:
    """Flag transactions initiated in the small hours (00:00-05:59)."""
    try:
        hour = datetime.fromisoformat(txn["timestamp"]).hour
    except (KeyError, TypeError, ValueError):
        return None
    if hour in UNUSUAL_HOURS:
        return _indicator("unusual_hours", "low",
                          f"Transaction timestamp is {txn['timestamp']} (overnight).",
                          [txn["evidence_id"]])
    return None


def check_dispute_history(history) -> list[dict]:
    """Flag prior disputes; a past CONFIRMED fraud makes repeat
    victimization more likely (still not proof for this case)."""
    out = []
    disputes = (history or {}).get("prior_disputes") or []
    if disputes:
        out.append(_indicator(
            "prior_disputes", "low",
            f"Customer has {len(disputes)} prior dispute(s) on file.",
            [history["evidence_id"]]))
    if any(d.get("outcome") == "fraud_confirmed" for d in disputes):
        out.append(_indicator(
            "repeat_victimization", "medium",
            "A prior dispute was confirmed as fraud - repeat victimization pattern.",
            [history["evidence_id"]]))
    return out


def check_beneficiary_keywords(txn) -> dict | None:
    """Flag beneficiary names containing typical scam vocabulary."""
    beneficiary = ((txn or {}).get("beneficiary") or "").lower()
    hits = [w for w in SUSPICIOUS_BENEFICIARY_WORDS if w in beneficiary]
    if hits:
        return _indicator(
            "suspicious_beneficiary_name", "medium",
            f"Beneficiary name contains flagged word(s): {', '.join(hits)}.",
            [txn["evidence_id"]])
    return None


def find_duplicate_candidates(customer_id, txn, all_transactions) -> list[str]:
    """Find OTHER transactions by the same customer with the same merchant
    and amount within a short time window - the signature of a duplicate.

    Returns a list of sibling transaction IDs (excluding txn itself).
    """
    if not txn:
        return []
    candidates = []
    for other_id, other in (all_transactions or {}).items():
        if other_id == txn.get("transaction_id"):
            continue
        if other.get("customer_id") != customer_id:
            continue
        same_merchant = other.get("merchant") == txn.get("merchant") and txn.get("merchant")
        same_amount = other.get("amount") == txn.get("amount")
        if not (same_merchant and same_amount):
            continue
        try:
            delta = abs((datetime.fromisoformat(txn["timestamp"])
                         - datetime.fromisoformat(other["timestamp"])).total_seconds())
        except (KeyError, TypeError, ValueError):
            delta = 0
        if delta <= DUPLICATE_WINDOW_MINUTES * 60:
            candidates.append(other_id)
    return candidates


def find_contradictions(intake, evidence, history) -> list[str]:
    """Spot statements that conflict with records (or each other)."""
    contradictions = []
    claimed = (intake.get("extracted_facts") or {}).get("claimed_location")
    on_record = (history or {}).get("reported_location")
    if claimed and on_record and claimed.lower() != on_record.lower():
        contradictions.append(
            f"Complaint states location '{claimed}' but customer record shows '{on_record}'.")
    txn_id = intake.get("transaction_id")
    verified = (history or {}).get("verified_confirmations") or []
    if (txn_id in verified
            and intake.get("allegation_type") in {"unauthorized_payment", "suspicious_payment"}):
        contradictions.append(
            f"Customer previously verified {txn_id} as legitimate but now disputes it "
            f"as {intake.get('allegation_type')}.")
    return contradictions


def analyze_risk(intake: dict, evidence: dict, data_file: str = None) -> dict:
    """Run every indicator rule and assemble the risk picture.

    Inputs:  intake   - Agent 1 output dict.
             evidence - Agent 2 output dict.
             data_file - optional fixture override (tests).
    Output: {
        "customer_history": {...} | None,
        "indicators": [...], "contradictions": [...],
        "unavailable_evidence": [...], "missing_evidence": [...],
        "evidence_ids": [...],
        "fraud_determination": "not_made"   # hard-coded: never a verdict
    }
    """
    txn, device, auth = evidence.get("transaction"), evidence.get("device"), evidence.get("authentication")

    # Agent 3 owns the customer-history lookup.
    hist_resp = get_customer_dispute_history(intake.get("customer_id"), data_file=data_file)
    history = hist_resp["data"]

    reported_location = ((intake.get("extracted_facts") or {}).get("claimed_location")
                         or (history or {}).get("reported_location"))

    indicators = [i for i in [
        check_location_mismatch(reported_location, txn),
        check_device_recognition(device),
        check_amount(txn),
        check_unusual_time(txn),
        check_beneficiary_keywords(txn),
    ] if i]
    indicators += check_authentication(auth)
    indicators += check_dispute_history(history)

    # Duplicate-signature scan needs the full transaction table; if the
    # store can't be read we simply note it instead of failing.
    data, duplicate_note = {}, None
    if intake.get("allegation_type") == "duplicate_payment":
        try:
            data = load_synthetic_data(data_file)
        except Exception as exc:
            duplicate_note = f"duplicate scan skipped: {exc}"
    siblings = find_duplicate_candidates(
        intake.get("customer_id"), txn, data.get("transactions"))
    if siblings:
        indicators.append(_indicator(
            "possible_duplicate_pair", "medium",
            f"Matching charge(s) found: {', '.join(siblings)} "
            f"(same merchant and amount).",
            [txn["evidence_id"]] + [data["transactions"][s]["evidence_id"] for s in siblings]))

    unavailable = list(evidence.get("unavailable_evidence") or [])
    if hist_resp["status"] == "unavailable":
        unavailable.append("customer_history_service")
    missing = list(evidence.get("missing_evidence") or [])
    if hist_resp["status"] == "not_found":
        missing.append("customer_history_record")
    notes = [duplicate_note] if duplicate_note else []

    return {
        "customer_history": history,
        "reported_location_used": reported_location,
        "indicators": indicators,
        "contradictions": find_contradictions(intake, evidence, history),
        "unavailable_evidence": unavailable,
        "missing_evidence": missing,
        "notes": notes + (evidence.get("notes") or []),
        "evidence_ids": evidence.get("evidence_ids", []) + hist_resp["evidence_ids"],
        "fraud_determination": "not_made",
    }
