"""rag/retriever.py - Store policy chunks in ChromaDB and search them.

Two jobs:
    1. index_policies()  - load -> chunk -> embed -> upsert into ChromaDB.
    2. retrieve_policy_passages() - semantic search with citations,
       with explicit ABSTENTION when nothing is relevant enough.

Abstention rule: if the best match is still too far away (cosine distance
above RELEVANCE_THRESHOLD), we return status "abstain" instead of a weak
passage. Policy citations are never fabricated.

How it connects: used by tools/policy_tools.py; configured via
config.CHROMA_PATH (overridable for tests).
"""

import re

import chromadb

import config
from rag.document_loader import load_all_chunks
from rag.embeddings import get_embedding_function

COLLECTION_NAME = "banking_policies"

# Cosine distance = 1 - cosine_similarity. On this small corpus a distance
# below 0.75 is a genuinely relevant passage; above it we abstain.
RELEVANCE_THRESHOLD = 0.75


def _section_key(section_title: str) -> str:
    """Normalize a section title so the SAME logical section matches across
    versions even if its number changed (e.g. '4. Routing' vs '5. Routing')."""
    return re.sub(r"^\d+\.?\s*", "", section_title.strip().lower())


def _version_tuple(version: str) -> tuple:
    """'1.10' -> (1, 10) so numeric versions sort correctly."""
    return tuple(int(p) for p in version.split(".") if p.isdigit())


def keep_latest_versions(candidates: list[dict]) -> list[dict]:
    """From candidate chunks, keep only the NEWEST version of each logical
    section (same document_id + section), decided by Effective-Date then
    version number. Superseded policy text can never be cited.
    """
    latest = {}
    for cand in candidates:
        key = (cand["citation"]["document_id"], _section_key(cand["citation"]["section"]))
        recency = (cand["citation"]["effective_date"],
                   _version_tuple(cand["citation"]["version"]))
        if key not in latest or recency > latest[key][0]:
            latest[key] = (recency, cand)
    return [cand for _, cand in latest.values()]


def get_collection(chroma_path: str = None):
    """Open (or create) the persistent ChromaDB collection.

    Cosine space is set in metadata so distances are comparable across runs.
    """
    client = chromadb.PersistentClient(path=chroma_path or config.CHROMA_PATH)
    return client.get_or_create_collection(
        name=COLLECTION_NAME,
        embedding_function=get_embedding_function(),
        metadata={"hnsw:space": "cosine"},
    )


def index_policies(policies_dir: str = None, chroma_path: str = None) -> int:
    """Index every policy chunk into ChromaDB. Idempotent (upsert).

    Returns the number of chunks stored. Re-running after a policy edit
    refreshes chunks in place - the version is part of each chunk_id.
    """
    chunks = load_all_chunks(policies_dir)
    collection = get_collection(chroma_path)
    collection.upsert(
        ids=[c["chunk_id"] for c in chunks],
        documents=[c["text"] for c in chunks],
        metadatas=[{
            "document_name": c["document_name"],
            "document_id": c["document_id"],
            "version": c["version"],
            "effective_date": c["effective_date"],
            "section": c["section"],
        } for c in chunks],
    )
    return len(chunks)


def retrieve_policy_passages(query: str, top_k: int = 3, chroma_path: str = None) -> dict:
    """Semantic-search the policy index and return cited passages.

    Input:  query - free text (built from allegation + indicators).
            top_k - max passages to return.
    Output: {
        "status": "ok" | "abstain" | "empty_index",
        "passages": [{"text", "distance",
                      "citation": {"document_name","document_id",
                                   "version","section","chunk_id"}}],
        "message": human-readable note
    }
    """
    collection = get_collection(chroma_path)
    if collection.count() == 0:
        return {"status": "empty_index", "passages": [],
                "message": "Policy index is empty - run index_policies() first."}

    # Over-fetch: superseded chunks get dropped afterwards, so we ask for
    # more than top_k to make sure enough CURRENT sections survive.
    fetch = min(top_k * 4, collection.count())
    results = collection.query(query_texts=[query], n_results=fetch,
                               include=["documents", "metadatas", "distances"])

    candidates = []
    for chunk_id, doc_text, meta, dist in zip(results["ids"][0],
                                              results["documents"][0],
                                              results["metadatas"][0],
                                              results["distances"][0]):
        if dist <= RELEVANCE_THRESHOLD:  # only keep genuinely relevant hits
            candidates.append({
                "text": doc_text,
                "distance": round(float(dist), 4),
                "citation": {
                    "document_name": meta["document_name"],
                    "document_id": meta["document_id"],
                    "version": meta["version"],
                    "effective_date": meta["effective_date"],
                    "section": meta["section"],
                    "chunk_id": chunk_id,
                },
            })

    # Latest-version rule: for each logical section keep only the chunk from
    # the newest effective policy version, then take the top_k most relevant.
    passages = sorted(keep_latest_versions(candidates),
                      key=lambda c: c["distance"])[:top_k]

    if not passages:
        return {"status": "abstain", "passages": [],
                "message": f"No policy passage within relevance threshold "
                           f"({RELEVANCE_THRESHOLD}) for this query - abstaining."}
    return {"status": "ok", "passages": passages,
            "message": f"{len(passages)} relevant policy passage(s) retrieved."}
