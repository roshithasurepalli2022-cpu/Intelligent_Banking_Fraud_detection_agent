# AI-Powered Banking Fraud Investigation and Dispute Resolution

Capstone project for **FinTrust Bank** (fictional). An AI assistant that reads
a customer dispute, collects evidence, cites banking policy, flags risk
indicators, and recommends an investigation route — while a **human analyst
always makes the final routing decision**.

> All data is synthetic training data. The system never declares fraud,
> issues refunds, freezes accounts, or makes final decisions.

## Architecture at a glance

```
Streamlit UI (6 screens)  --requests-->  FastAPI (auth, RBAC, validation, audit)
                                              |
                       +----------------------+----------------------+
                       | LangGraph workflow   |  Google ADK workflow  |
                       | (SQLite checkpoints  |  (SequentialAgent +   |
                       |  + interrupt gate)   |   BaseAgent stages)   |
                       +----------------------+----------------------+
                                  shared agent functions (agents/*)
                  intake -> evidence -> risk -> policy-RAG -> report
                                              |
                tools/* (read-only mock)  rag/* (ChromaDB + MiniLM)
                                              |
                              SQLite: cases, results, evidence,
                              decisions, append-only audit
```

The six agents: **intake → transaction/device evidence → risk/history →
policy retrieval → reporting → human review**. Agents 1–5 are plain Python
functions shared by both runtimes — that is what makes the parity test
(meaningful, deterministic) possible.

## Quick start

```bash
cd banking_fraud_investigation
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # paste your GEMINI_API_KEY

# 1. API (Swagger at http://localhost:8000/docs)
uvicorn main:app --reload

# 2. Dashboard (http://localhost:8501)
streamlit run app.py

# 3. Tests + framework comparison
pytest tests/ -v
python scripts/compare_frameworks.py
```

## Demo walkthrough (5 minutes)

1. **UI**: Screen 1 → submit complaint `BFS-FRD-1001` (pre-filled reference case).
2. **UI**: Screen 3 → pick `langgraph` → *Run investigation* → inspect evidence,
   indicators, policy citations.
3. **UI**: Screen 4 → AI report: `priority_review_queue`, elevated, citations.
4. **UI**: Screen 5 → sign in as **Analyst** → approve with rationale → final routing.
5. **UI**: Screen 6 → audit trail: creation → evidence → policy → recommendation → decision.
6. **Swagger**: try `POST /cases/{id}/decision` as viewer → `403` (gate enforced).
7. **Terminal**: `python scripts/compare_frameworks.py` → identical reports, both runtimes.

Auth tokens for the demo (from `.env`): analyst `dev-analyst-token-12345`,
viewer `dev-viewer-token-67890` — header: `Authorization: Bearer <token>`.

## Project layout

```
app.py main.py config.py requirements.txt .env.example
agents/          six agent modules (shared functions) + llm_client
orchestration/   langgraph_workflow.py | google_adk_workflow.py
tools/           read-only mock evidence tools (4) + common envelope
api/             routes.py, schemas.py, security.py
database/        models.py (DDL), db.py (CRUD)
rag/             document_loader, embeddings, retriever, policies/*.md
data/            synthetic_cases.json   audit/ audit_service.py
tests/           conftest + 5 test files (38 tests)
scripts/         compare_frameworks.py  docs/  DEVIN_ASSIGNMENT.md
```

## Key guarantees

- `human_review_required: true` and `fraud_determination: "not_made"` are
  hard-coded into every report.
- Analyst decisions require role `analyst` + non-empty rationale; identity
  comes from the auth token; one decision per case (never overwritten).
- Policy citations are real retrieved chunks — abstained when nothing
  relevant, and only the **latest effective version** is cited.
- All inputs (complaint text, policy docs, tool responses) are treated as
  untrusted: sanitization, delimited prompting, schema-constrained output.
