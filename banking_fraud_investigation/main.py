"""main.py - FastAPI application entry point.

Run with:   uvicorn main:app --reload
Docs:       Swagger UI at http://localhost:8000/docs  (auto-generated),
            OpenAPI spec at http://localhost:8000/openapi.json

On startup the SQLite schema is created if missing.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from api.routes import router
from database.db import init_db
from rag.retriever import index_policies

OPENAPI_TAGS = [
    {"name": "Cases", "description": "Create and read dispute cases."},
    {"name": "Investigation", "description": "Run and read AI investigations."},
    {"name": "Human Review", "description": "Analyst decision gate (analyst role only)."},
    {"name": "Audit", "description": "Append-only case audit history."},
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: create the SQLite tables, then (re)index the policy chunks
    so retrieval works even on a fresh machine. Indexing is idempotent;
    if it fails we log a warning - the policy agent will abstain honestly
    instead of the API going down."""
    init_db()
    try:
        print(f"policy index ready: {index_policies()} chunks")
    except Exception as exc:
        print(f"WARNING: policy index unavailable at startup: {exc}")
    yield


app = FastAPI(
    title="FinTrust Fraud Investigation API",
    description="AI-assisted fraud investigation with a mandatory human "
                "decision gate. All data is fictional training data.",
    version="0.1.0",
    lifespan=lifespan,
    openapi_tags=OPENAPI_TAGS,
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    """Safety net: unexpected failures return a clean 500 without leaking
    stack traces or internals to API clients."""
    return JSONResponse(status_code=500, content={"detail": "Internal server error."})


@app.get("/health", tags=["Health"], summary="Liveness probe")
def health_check() -> dict:
    """Returns {"status": "ok"} so callers can verify the API is up."""
    return {"status": "ok"}


app.include_router(router)
