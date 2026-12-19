"""api/schemas.py - Pydantic request/response models for the REST API.

Pydantic validates every incoming request BEFORE it reaches our logic:
wrong types, missing fields and overlong text are rejected with a 422.

How it connects: used by api/routes.py; also shapes the Swagger docs.
"""

from typing import Literal

from pydantic import BaseModel, Field


class ComplaintCreateRequest(BaseModel):
    """Body for POST /cases - creates a dispute case."""

    case_id: str = Field(pattern=r"^BFS-[A-Z]+-\d+$",
                         examples=["BFS-FRD-1001"])
    customer_id: str = Field(pattern=r"^CUST-\d+$", examples=["CUST-1024"])
    transaction_id: str = Field(pattern=r"^TXN-\d+$", examples=["TXN-98765"])
    allegation_type: Literal["unauthorized_payment", "duplicate_payment",
                             "suspicious_payment"]
    complaint_text: str = Field(min_length=10, max_length=5000)
    reported_location: str | None = Field(default=None, max_length=100)


class InvestigateRequest(BaseModel):
    """Body for POST /cases/{id}/investigate - picks the runtime."""

    framework: Literal["langgraph", "adk"] = "langgraph"
    use_llm: bool = True  # False = deterministic mode (tests/demos offline)


class AnalystDecisionRequest(BaseModel):
    """Body for POST /cases/{id}/decision - analyst-only gate.

    Note: analyst identity is NOT a field - it comes from the auth token,
    so no one can impersonate a reviewer through the request body.
    """

    decision: Literal["approve", "reject"]
    rationale: str = Field(min_length=5, max_length=2000,
                           description="Mandatory written reason for the decision.")
