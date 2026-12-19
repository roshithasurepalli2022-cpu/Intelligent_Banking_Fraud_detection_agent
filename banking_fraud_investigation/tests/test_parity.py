"""tests/test_parity.py - Scenario 12: LangGraph vs Google ADK parity.

Both runtimes run the SAME synthetic fixtures through the SAME shared
agent functions, so their normalized reports must be structurally and
semantically identical (volatile fields like generated_at excluded).
"""

import pytest

from orchestration import google_adk_workflow as adk
from orchestration import langgraph_workflow as lg

CASE_IDS = ["BFS-FRD-1001", "BFS-FRD-1002", "BFS-FRD-1003"]


def _run_lg(complaint: dict, chroma_path: str) -> dict:
    run = lg.start_investigation({**complaint, "use_llm": False,
                                  "chroma_path": chroma_path})
    return run["state"]["report"]


def _run_adk(complaint: dict, chroma_path: str) -> dict:
    run = adk.start_investigation({**complaint, "use_llm": False,
                                   "chroma_path": chroma_path})
    return run["state"]["report"]


def _normalize(report: dict) -> dict:
    """Strip volatile fields so two reports are comparable."""
    report = {k: v for k, v in report.items() if k != "generated_at"}
    return report


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_reports_identical_across_frameworks(data, chroma_path, case_id):
    complaint = data["complaints"][case_id]
    lg_report = _normalize(_run_lg(complaint, chroma_path))
    adk_report = _normalize(_run_adk(complaint, chroma_path))
    assert lg_report == adk_report


@pytest.mark.parametrize("case_id", CASE_IDS)
def test_key_findings_match(data, chroma_path, case_id):
    complaint = data["complaints"][case_id]
    a, b = _run_lg(complaint, chroma_path), _run_adk(complaint, chroma_path)

    assert a["schema_version"] == b["schema_version"]
    assert a["recommendation"]["route"] == b["recommendation"]["route"]
    assert a["recommendation"]["review_priority"] == b["recommendation"]["review_priority"]
    assert a["risk"]["indicators"] == b["risk"]["indicators"]
    assert a["recommendation"]["policy_citations_used"] == \
           b["recommendation"]["policy_citations_used"]
    assert a["recommendation"]["evidence_ids"] == b["recommendation"]["evidence_ids"]
    assert a["policy"]["status"] == b["policy"]["status"]
    assert a["human_review_required"] == b["human_review_required"] is True


def test_scenario_4_missing_policy_abstains(chroma_path):
    """A query with no relevant policy must abstain - no fabricated citations."""
    from rag.retriever import retrieve_policy_passages
    result = retrieve_policy_passages("best pizza toppings recipe",
                                      chroma_path=chroma_path)
    assert result["status"] == "abstain"
    assert result["passages"] == []


def test_latest_policy_version_cited(chroma_path):
    """Superseded v1.0 must never appear in citations."""
    from rag.retriever import retrieve_policy_passages
    result = retrieve_policy_passages(
        "unauthorized claims route to standard review queue",
        top_k=5, chroma_path=chroma_path)
    versions = {(p["citation"]["document_id"], p["citation"]["section"]):
                p["citation"]["version"] for p in result["passages"]}
    assert ("FT-POL-UNAUTH", "4. Routing") not in versions or \
           versions[("FT-POL-UNAUTH", "4. Routing")] == "1.2"
    assert all(p["citation"]["version"] != "1.0" or
               p["citation"]["document_id"] != "FT-POL-UNAUTH"
               for p in result["passages"])
