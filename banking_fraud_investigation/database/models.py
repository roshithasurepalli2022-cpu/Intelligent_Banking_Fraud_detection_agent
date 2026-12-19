"""database/models.py - Table definitions (DDL) for the SQLite store.

Why separate from db.py: the schema lives in one readable file - every
table and its purpose is visible at a glance. db.py only knows how to
connect and run statements.

Tables (per the spec):
    cases                 - one row per dispute case
    investigation_results - the normalized report JSON per case
    evidence_records      - each evidence source record with its ID
    analyst_decisions     - one row per case (PK = case_id: a decision can
                            never be silently overwritten)
    audit_events          - append-only event log
"""

CASES_TABLE = """
CREATE TABLE IF NOT EXISTS cases (
    case_id         TEXT PRIMARY KEY,
    customer_id     TEXT NOT NULL,
    transaction_id  TEXT NOT NULL,
    allegation_type TEXT NOT NULL,
    complaint_text  TEXT NOT NULL,
    reported_location TEXT,
    status          TEXT NOT NULL,
    created_by      TEXT NOT NULL,
    created_at      TEXT NOT NULL
)"""

INVESTIGATION_RESULTS_TABLE = """
CREATE TABLE IF NOT EXISTS investigation_results (
    case_id      TEXT PRIMARY KEY,
    framework    TEXT NOT NULL,          -- 'langgraph' or 'adk'
    report_json  TEXT NOT NULL,          -- full normalized InvestigationReport
    status       TEXT NOT NULL,
    created_at   TEXT NOT NULL
)"""

EVIDENCE_RECORDS_TABLE = """
CREATE TABLE IF NOT EXISTS evidence_records (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id      TEXT NOT NULL,
    evidence_id  TEXT NOT NULL,          -- e.g. 'EV-TXN-98765'
    record_json  TEXT NOT NULL,
    recorded_at  TEXT NOT NULL
)"""

ANALYST_DECISIONS_TABLE = """
CREATE TABLE IF NOT EXISTS analyst_decisions (
    case_id            TEXT PRIMARY KEY,  -- one decision per case, enforced
    analyst_id         TEXT NOT NULL,
    decision           TEXT NOT NULL,
    rationale          TEXT NOT NULL,
    decided_at         TEXT NOT NULL,
    recommended_route  TEXT,
    final_routing      TEXT
)"""

AUDIT_EVENTS_TABLE = """
CREATE TABLE IF NOT EXISTS audit_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,  -- append order preserved
    case_id     TEXT NOT NULL,
    event_type  TEXT NOT NULL,
    actor       TEXT NOT NULL,
    details     TEXT,                               -- JSON string
    created_at  TEXT NOT NULL
)"""

ALL_TABLES = [
    CASES_TABLE,
    INVESTIGATION_RESULTS_TABLE,
    EVIDENCE_RECORDS_TABLE,
    ANALYST_DECISIONS_TABLE,
    AUDIT_EVENTS_TABLE,
]
