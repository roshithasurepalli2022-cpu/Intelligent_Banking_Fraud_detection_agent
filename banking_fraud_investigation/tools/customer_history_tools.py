"""tools/customer_history_tools.py - Read-only mock 'customer history service'.

Simulates the bank's customer profile + dispute-history lookup:
reported location, prior disputes and verified transaction confirmations.
Read-only: never modifies records.

How it connects: called by agents/risk_agent.py (Phase 5).
"""

from tools.common import (
    load_synthetic_data,
    ok_response,
    not_found_response,
    unavailable_response,
)

# Flip to False inside tests to simulate a backend outage.
SERVICE_AVAILABLE = True


def get_customer_dispute_history(customer_id: str, data_file: str = None) -> dict:
    """Fetch a customer's dispute history and declared facts.

    Input:  customer_id - e.g. "CUST-1024"
            data_file   - optional fixture override (used by tests)
    Output: standard envelope. On success, 'data' holds reported_location,
            location_reported_at, verified_confirmations (transactions the
            customer already confirmed as legitimate) and prior_disputes.
    """
    tool_name = "get_customer_dispute_history"

    if not SERVICE_AVAILABLE:
        return unavailable_response(tool_name, "Customer history service is unavailable.")

    if not customer_id or not str(customer_id).strip():
        return not_found_response(tool_name, "<empty>", "A customer_id is required.")

    try:
        data = load_synthetic_data(data_file)
    except Exception as exc:
        return unavailable_response(tool_name, f"Could not read customer store: {exc}")

    customer = data.get("customers", {}).get(customer_id)
    if customer is None:
        return not_found_response(
            tool_name, customer_id, f"No customer record for '{customer_id}'."
        )
    return ok_response(tool_name, customer, [customer["evidence_id"]])
