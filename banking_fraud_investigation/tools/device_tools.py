"""tools/device_tools.py - Read-only mock 'device & authentication service'.

Simulates the bank's device-recognition and login/authentication lookup.
Returns both records for a transaction together, because investigators
always review them side by side. Read-only: never modifies records.

How it connects: called by agents/transaction_agent.py (Phase 5).
"""

from tools.common import (
    load_synthetic_data,
    ok_response,
    not_found_response,
    unavailable_response,
)

# Flip to False inside tests to simulate a backend outage.
SERVICE_AVAILABLE = True


def get_device_and_authentication_details(transaction_id: str, data_file: str = None) -> dict:
    """Fetch device-recognition and authentication evidence for a transaction.

    Input:  transaction_id - e.g. "TXN-98765"
            data_file      - optional fixture override (used by tests)
    Output: standard envelope. On success, 'data' = {
                "device": {...recognition info...} or None,
                "authentication": {...login/OTP evidence...} or None
            }
            If only one record exists the other is None and the message
            says what is missing - partial evidence is still evidence.
    """
    tool_name = "get_device_and_authentication_details"

    if not SERVICE_AVAILABLE:
        return unavailable_response(tool_name, "Device/authentication service is unavailable.")

    if not transaction_id or not str(transaction_id).strip():
        return not_found_response(tool_name, "<empty>", "A transaction_id is required.")

    try:
        data = load_synthetic_data(data_file)
    except Exception as exc:
        return unavailable_response(tool_name, f"Could not read device/auth store: {exc}")

    device = data.get("device_records", {}).get(transaction_id)
    auth = data.get("auth_records", {}).get(transaction_id)

    if device is None and auth is None:
        return not_found_response(
            tool_name, transaction_id,
            f"No device or authentication records for '{transaction_id}'."
        )

    evidence_ids = [rec["evidence_id"] for rec in (device, auth) if rec]
    missing = []
    if device is None:
        missing.append("device record")
    if auth is None:
        missing.append("authentication record")
    message = f"Missing: {', '.join(missing)}." if missing else ""

    return ok_response(
        tool_name, {"device": device, "authentication": auth}, evidence_ids, message
    )
