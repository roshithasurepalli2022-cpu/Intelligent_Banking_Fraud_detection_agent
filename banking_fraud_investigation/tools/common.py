"""tools/common.py - Shared helpers for the mock evidence tools.

Why this file exists:
    - All tools must return the SAME response envelope so agents and tests
      can handle them uniformly.
    - All tools read from the same synthetic JSON file, so loading logic
      lives here once (no duplicate code).

How it connects: imported by every file in tools/.
"""

import json
from pathlib import Path

# The single source of fictional banking records.
DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "synthetic_cases.json"


def load_synthetic_data(data_file=None) -> dict:
    """Load the synthetic banking dataset from JSON.

    Input:  data_file (optional) - path override so tests can inject
            temporary fixture data without touching the real file.
    Output: the parsed JSON as a Python dict.
    Raises: FileNotFoundError / json.JSONDecodeError - callers turn these
            into a friendly "unavailable" response instead of crashing.
    """
    path = Path(data_file) if data_file else DATA_FILE
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def ok_response(tool_name: str, data: dict, evidence_ids: list, message: str = "") -> dict:
    """Build the standard SUCCESS envelope every tool returns."""
    return {
        "tool": tool_name,
        "status": "ok",
        "data": data,
        "evidence_ids": evidence_ids,
        "message": message,
        "fictional_data": True,
    }


def not_found_response(tool_name: str, lookup_id: str, message: str = "") -> dict:
    """Build the standard 'record does not exist' envelope.

    Missing data is a normal outcome, not a crash - the investigation
    continues and reports the gap as missing evidence.
    """
    return {
        "tool": tool_name,
        "status": "not_found",
        "data": None,
        "evidence_ids": [],
        "message": message or f"No record found for '{lookup_id}'.",
        "fictional_data": True,
    }


def unavailable_response(tool_name: str, message: str = "") -> dict:
    """Build the standard 'service is down' envelope.

    Returned when the (simulated) backend service cannot be reached or
    the data file cannot be read. Evidence is reported as unavailable -
    never invented.
    """
    return {
        "tool": tool_name,
        "status": "unavailable",
        "data": None,
        "evidence_ids": [],
        "message": message or f"{tool_name} service is currently unavailable.",
        "fictional_data": True,
    }
