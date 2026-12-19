"""rag/embeddings.py - The embedding function for policy RAG.

Uses ChromaDB's built-in DefaultEmbeddingFunction, which is the
all-MiniLM-L6-v2 model running locally via ONNX. That means:
    - the exact model requested (all-MiniLM-L6-v2);
    - no external API calls - free, offline and deterministic;
    - identical vectors every run, which tests and parity checks need.

How it connects: passed to the ChromaDB collection in rag/retriever.py;
ChromaDB calls it automatically when indexing and querying.
"""

from chromadb.utils.embedding_functions import DefaultEmbeddingFunction


def get_embedding_function():
    """Return the all-MiniLM-L6-v2 ONNX embedding function.

    Input:  none.
    Output: a ChromaDB-compatible embedding function. ChromaDB calls it
            internally - we never embed text by hand.
    """
    return DefaultEmbeddingFunction()
