"""database/db.py - SQLite persistence: connection + simple CRUD helpers.

Beginner notes:
    - sqlite3.Row as row_factory -> rows behave like dicts.
    - Complex objects (reports, evidence) are stored as JSON text and
      parsed back on read - simple and enough for a capstone.
    - Tests point config.DATABASE_PATH at a temp file; every function
      opens a fresh connection, so no global state to clean up.

How it connects: used by api/routes.py and audit/audit_service.py.
"""

import json
import sqlite3
from datetime import datetime, timezone

import config
from database import models


def utcnow() -> str:
    """ISO-8601 UTC timestamp - one format everywhere."""
    return datetime.now(timezone.utc).isoformat()


def get_connection() -> sqlite3.Connection:
    """Open a SQLite connection to the configured database file."""
    conn = sqlite3.connect(config.DATABASE_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Create all tables if they don't exist (safe to call repeatedly)."""
    with get_connection() as conn:
        for ddl in models.ALL_TABLES:
            conn.execute(ddl)


def create_case(case: dict, created_by: str) -> dict:
    """Insert a new case row. Raises ValueError if the case_id exists."""
    try:
        with get_connection() as conn:
            conn.execute(
                "INSERT INTO cases (case_id, customer_id, transaction_id,"
                " allegation_type, complaint_text, reported_location, status,"
                " created_by, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (case["case_id"], case["customer_id"], case["transaction_id"],
                 case["allegation_type"], case["complaint_text"],
                 case.get("reported_location"), "created", created_by, utcnow()))
    except sqlite3.IntegrityError:
        raise ValueError(f"Case '{case['case_id']}' already exists.")
    return get_case(case["case_id"])


def get_case(case_id: str) -> dict | None:
    """Fetch one case row as a dict (None if missing)."""
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
    return dict(row) if row else None


def update_case_status(case_id: str, status: str) -> None:
    """Move a case to a new lifecycle status."""
    with get_connection() as conn:
        conn.execute("UPDATE cases SET status = ? WHERE case_id = ?", (status, case_id))


def save_investigation_result(case_id: str, framework: str, report: dict, status: str) -> None:
    """Store (or refresh) the normalized report for a case."""
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO investigation_results (case_id, framework, report_json,"
            " status, created_at) VALUES (?,?,?,?,?)"
            " ON CONFLICT(case_id) DO UPDATE SET framework=excluded.framework,"
            " report_json=excluded.report_json, status=excluded.status,"
            " created_at=excluded.created_at",
            (case_id, framework, json.dumps(report), status, utcnow()))


def get_investigation_result(case_id: str) -> dict | None:
    """Fetch the stored report; parses report_json back into a dict."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM investigation_results WHERE case_id = ?", (case_id,)).fetchone()
    if not row:
        return None
    result = dict(row)
    result["report"] = json.loads(result.pop("report_json"))
    return result


def save_evidence_records(case_id: str, evidence: dict) -> int:
    """Persist each evidence source record under its evidence ID.

    Returns how many records were stored.
    """
    count = 0
    with get_connection() as conn:
        for key in ("transaction", "device", "authentication", "customer_history"):
            record = evidence.get(key) or {}
            evidence_id = record.get("evidence_id")
            if evidence_id:
                conn.execute(
                    "INSERT INTO evidence_records (case_id, evidence_id,"
                    " record_json, recorded_at) VALUES (?,?,?,?)",
                    (case_id, evidence_id, json.dumps(record), utcnow()))
                count += 1
    return count


def save_analyst_decision(case_id: str, record: dict) -> None:
    """Persist the analyst decision. case_id is the PRIMARY KEY, so a second
    decision for the same case raises ValueError - decisions are never
    silently overwritten."""
    try:
        with get_connection() as conn:
            conn.execute(
                "INSERT INTO analyst_decisions (case_id, analyst_id, decision,"
                " rationale, decided_at, recommended_route, final_routing)"
                " VALUES (?,?,?,?,?,?,?)",
                (case_id, record["analyst_id"], record["decision"], record["rationale"],
                 record["decided_at"], record.get("recommended_route"),
                 record.get("final_routing")))
    except sqlite3.IntegrityError:
        raise ValueError(f"A decision already exists for case '{case_id}'.")


def get_analyst_decision(case_id: str) -> dict | None:
    """Fetch the recorded analyst decision (None if not decided yet)."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM analyst_decisions WHERE case_id = ?", (case_id,)).fetchone()
    return dict(row) if row else None
