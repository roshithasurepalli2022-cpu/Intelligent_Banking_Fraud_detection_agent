"""agents/transaction_agent.py - Agent 2: Transaction & Device Evidence.

Responsibilities (from the spec):
    - Retrieve transaction details (amount, currency, channel,
      merchant/beneficiary, timestamp, status).
    - Retrieve device recognition information.
    - Retrieve login/authentication evidence.
    - Attach evidence source IDs to everything.

No LLM is needed here - this agent is pure evidence retrieval and
packaging. Deterministic code keeps results reproducible and testable.

How it connects: calls the mock tools in tools/; its output dict feeds
agents/risk_agent.py and agents/reporting_agent.py.
"""

from tools.transaction_tools import get_transaction_details
from tools.device_tools import get_device_and_authentication_details


def collect_transaction_and_device_evidence(transaction_id: str, data_file: str = None) -> dict:
    """Gather all transactional evidence for one disputed transaction.

    Input:  transaction_id - e.g. "TXN-98765" (None/blank is tolerated).
            data_file      - optional fixture override (tests only).
    Output: {
        "transaction": {...} | None,      # core txn record
        "device": {...} | None,           # device-recognition record
        "authentication": {...} | None,   # login/OTP evidence
        "evidence_ids": [...],            # every source ID collected
        "tool_status": {"transaction": ..., "device_and_auth": ...},
        "unavailable_evidence": [...],    # services that were down
        "missing_evidence": [...],        # records that don't exist
        "notes": [...]                    # tool messages worth showing
    }
    Example:
        >>> ev = collect_transaction_and_device_evidence("TXN-98765")
        >>> ev["transaction"]["amount"]
        45000
    """
    txn_resp = get_transaction_details(transaction_id, data_file=data_file)
    dev_resp = get_device_and_authentication_details(transaction_id, data_file=data_file)

    device, auth = None, None
    if dev_resp["status"] == "ok" and dev_resp["data"]:
        device = dev_resp["data"].get("device")
        auth = dev_resp["data"].get("authentication")

    # Track which services failed vs which records simply don't exist.
    unavailable, missing = [], []
    if txn_resp["status"] == "unavailable":
        unavailable.append("transaction_service")
    elif txn_resp["status"] == "not_found":
        missing.append("transaction_record")
    if dev_resp["status"] == "unavailable":
        unavailable.append("device_auth_service")
    elif dev_resp["status"] == "ok":
        if device is None:
            missing.append("device_record")
        if auth is None:
            missing.append("authentication_record")
    else:
        missing.append("device_and_auth_records")

    return {
        "transaction": txn_resp["data"],
        "device": device,
        "authentication": auth,
        "evidence_ids": txn_resp["evidence_ids"] + dev_resp["evidence_ids"],
        "tool_status": {"transaction": txn_resp["status"], "device_and_auth": dev_resp["status"]},
        "unavailable_evidence": unavailable,
        "missing_evidence": missing,
        "notes": [m for m in (txn_resp["message"], dev_resp["message"]) if m],
    }
