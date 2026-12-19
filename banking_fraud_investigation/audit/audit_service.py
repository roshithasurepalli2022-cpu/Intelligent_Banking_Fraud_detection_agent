"""audit/audit_service.py - Append-only audit trail.

Every meaningful action (case created, evidence collected, AI
recommendation produced, analyst decision) becomes one immutable event.
There are NO update or delete functions here - audit history can only be
appended to and read, which is what makes it a trustworthy trace.

How it connects: called by api/routes.py at each lifecycle step.
"""

import json

from database.db import get_connection, utcnow


def record_audit_event(case_id: str, event_type: str, actor: str,
                       details: dict = None) -> int:
    """Append one audit event and return its id.

    Inputs:
        case_id    - the case the event belongs to.
        event_type - e.g. 'case_created', 'evidence_collected',
                     'ai_recommendation_generated', 'analyst_decision'.
        actor      - who/what caused it (user_id or 'system').
        details    - optional JSON-serializable payload.
    """
    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO audit_events (case_id, event_type, actor, details,"
            " created_at) VALUES (?,?,?,?,?)",
            (case_id, event_type, actor,
             json.dumps(details) if details else None, utcnow()))
        return cursor.lastrowid


def get_audit_history(case_id: str) -> list[dict]:
    """Return every event for a case, oldest first, details parsed."""
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM audit_events WHERE case_id = ? ORDER BY id ASC",
            (case_id,)).fetchall()
    events = []
    for row in rows:
        event = dict(row)
        if event["details"]:
            event["details"] = json.loads(event["details"])
        events.append(event)
    return events
