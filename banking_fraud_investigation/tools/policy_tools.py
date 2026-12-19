"""tools/policy_tools.py - Read-only mock 'policy search service'.

Wraps the RAG retriever so policy search has the same envelope as every
other evidence tool. Read-only: it queries the index, never writes.

How it connects: called by agents/policy_agent.py.
"""

from tools.common import ok_response, not_found_response, unavailable_response

# Flip to False inside tests to simulate a policy-service outage.
SERVICE_AVAILABLE = True


def search_banking_policy(query: str, top_k: int = 3, chroma_path: str = None) -> dict:
    """Search fictional banking policies for passages relevant to a query.

    Input:  query - free text, e.g. "unauthorized payment routing".
            top_k - max passages.
    Output: standard envelope. 'ok' -> data["passages"] with citations;
            'not_found' -> the retriever abstained (no relevant policy);
            'unavailable' -> the index could not be searched at all.
    """
    tool_name = "search_banking_policy"
    if not SERVICE_AVAILABLE:
        return unavailable_response(tool_name, "Policy search service is unavailable.")
    if not query or not query.strip():
        return not_found_response(tool_name, "<empty>", "A search query is required.")

    # Imported lazily so indexing/embedding loads only when actually used.
    from rag.retriever import retrieve_policy_passages
    try:
        result = retrieve_policy_passages(query, top_k=top_k, chroma_path=chroma_path)
    except Exception as exc:
        return unavailable_response(tool_name, f"Policy index could not be searched: {exc}")

    if result["status"] == "ok":
        evidence_ids = [p["citation"]["chunk_id"] for p in result["passages"]]
        return ok_response(tool_name, {"query": query, "passages": result["passages"]},
                           evidence_ids, result["message"])
    # "abstain" and "empty_index" both mean: no citable policy - say so.
    return not_found_response(tool_name, query, result["message"])
