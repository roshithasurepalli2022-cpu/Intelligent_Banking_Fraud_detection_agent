"""tests/conftest.py - Shared fixtures for the whole suite.

The SAME synthetic fixtures feed both orchestration frameworks - that is
what makes the parity test honest.

    data        - the fictional dataset (read-only).
    chroma_path - a throwaway ChromaDB index built once per test session
                  (policy retrieval is real, not mocked).
    api_client  - a TestClient with DATABASE_PATH pointed at a temp file
                  and the active-run registry cleared.
    headers     - analyst / viewer auth headers from the .env tokens.
"""

import sys
from pathlib import Path

import pytest

# Make the project root importable no matter where pytest is launched from.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import config
from tools.common import load_synthetic_data


@pytest.fixture(scope="session")
def data() -> dict:
    """The fictional FinTrust dataset (never modified by tests)."""
    return load_synthetic_data()


@pytest.fixture(scope="session")
def chroma_path(tmp_path_factory) -> str:
    """A temporary ChromaDB index, built once and reused by all tests."""
    path = str(tmp_path_factory.mktemp("chroma_test"))
    from rag.retriever import index_policies
    index_policies(chroma_path=path)
    return path


@pytest.fixture()
def api_client(tmp_path, monkeypatch, chroma_path):
    """FastAPI TestClient wired to a temp DB + temp policy index."""
    monkeypatch.setattr(config, "DATABASE_PATH", str(tmp_path / "test_cases.db"))
    monkeypatch.setattr(config, "CHROMA_PATH", chroma_path)
    from api import routes
    routes._ACTIVE_RUNS.clear()
    from fastapi.testclient import TestClient
    from main import app
    with TestClient(app) as client:  # lifespan -> init_db() + policy index
        yield client


def _token_for(role: str) -> str:
    """Look up the .env token that maps to a role."""
    return next(t for t, u in config.API_TOKENS.items() if u["role"] == role)


@pytest.fixture()
def analyst_headers() -> dict:
    return {"Authorization": f"Bearer {_token_for('analyst')}"}


@pytest.fixture()
def viewer_headers() -> dict:
    return {"Authorization": f"Bearer {_token_for('viewer')}"}
