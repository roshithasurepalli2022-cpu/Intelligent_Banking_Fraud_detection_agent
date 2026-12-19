"""agents/policy_agent.py - Agent 4: Banking Policy Retrieval.

Responsibilities (from the spec):
    - Retrieve relevant synthetic policy passages via vector search.
    - Return document name, version, section and chunk references.
    - Provide citations the reporting agent can attach to recommendations.
    - ABSTAIN when no relevant policy exists - never fabricate policy.

How it connects: takes Agent 1 + Agent 3 outputs to build the search query;
its citations feed agents/reporting_agent.py.
"""

from tools.policy_tools import search_banking_policy


def build_policy_query(intake: dict, risk: dict) -> str:
    """Turn the case into a semantic search query.

    Combines the allegation type with indicator codes and the disputed
    channel, e.g. "unauthorized_payment dispute routing location_mismatch
    unrecognized_device online_card_payment" - so retrieval finds the
    right policy document AND the right section.
    """
    codes = " ".join(i["code"] for i in risk.get("indicators", []))
    parts = [intake.get("allegation_type") or "payment_dispute",
             "dispute investigation routing",
             codes]
    return " ".join(p for p in parts if p)


def retrieve_policies(intake: dict, risk: dict, top_k: int = 4,
                      chroma_path: str = None) -> dict:
    """Retrieve cited policy passages for this case, or abstain.

    Input:  intake - Agent 1 output; risk - Agent 3 output.
    Output: {
        "status": "ok" | "abstain" | "unavailable",
        "query": the search text used (for the audit trail),
        "citations": [{text, distance, citation:{document_name,
                     document_id, version, section, chunk_id}}],
        "abstention_reason": str | None
    }
    """
    query = build_policy_query(intake, risk)
    resp = search_banking_policy(query, top_k=top_k, chroma_path=chroma_path)

    if resp["status"] == "ok":
        return {"status": "ok", "query": query,
                "citations": resp["data"]["passages"], "abstention_reason": None}
    if resp["status"] == "unavailable":
        return {"status": "unavailable", "query": query, "citations": [],
                "abstention_reason": resp["message"]}
    return {"status": "abstain", "query": query, "citations": [],
            "abstention_reason": resp["message"]}
