"""tools/transaction_tools.py - Read-only mock 'transaction service'.

Simulates the bank's transaction lookup API. It ONLY reads the synthetic
JSON file - it can never create, change or delete banking records.

How it connects: called by agents/transaction_agent.py (Phase 5) and
directly by the orchestration tools layer.
"""

from tools.common import (
    load_synthetic_data,
    ok_response,
    not_found_response,
    unavailable_response,
)

# Flip to False inside tests to simulate a backend outage.
SERVICE_AVAILABLE = True


def get_transaction_details(transaction_id: str, data_file: str = None) -> dict:
    """Look up one transaction by its ID.

    Input:  transaction_id - e.g. "TXN-98765"
            data_file      - optional fixture override (used by tests)
    Output: standard envelope. On success, 'data' holds amount, currency,
            channel, merchant/beneficiary, timestamp, status and the
            transaction-associated location, plus its evidence_id.

    Example:
        >>> get_transaction_details("TXN-98765")["data"]["amount"]
        45000
    """
    tool_name = "get_transaction_details"

    # Simulated outage: report honestly instead of hanging or inventing data.
    if not SERVICE_AVAILABLE:
        return unavailable_response(tool_name, "Transaction service is unavailable.")

    # Empty/blank IDs are invalid input, not a service failure.
    if not transaction_id or not str(transaction_id).strip():
        return not_found_response(tool_name, "<empty>", "A transaction_id is required.")

    try:
        data = load_synthetic_data(data_file)
    except Exception as exc:  # file missing or corrupt -> service unavailable
        return unavailable_response(tool_name, f"Could not read transaction store: {exc}")

    txn = data.get("transactions", {}).get(transaction_id)
    if txn is None:
        return not_found_response(
            tool_name, transaction_id, f"No transaction record for '{transaction_id}'."
        )
    return ok_response(tool_name, txn, [txn["evidence_id"]])
