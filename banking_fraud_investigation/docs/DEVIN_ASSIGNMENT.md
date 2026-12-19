# Devin AI Engineering Assignment — Execution Record

> Honesty note: this document records work that Devin AI *actually executed
> and verified* during this project session. Every "verified" claim below is
> backed by a real command output produced in the workspace, not asserted
> retroactively.

## 1. Assignment given to Devin

> "Act as a Senior Python GenAI developer. Build the 'AI-Powered Banking Fraud
> Investigation and Dispute Resolution' capstone for fictional FinTrust Bank:
> a six-agent investigation system with LangGraph AND Google ADK orchestration,
> policy RAG (ChromaDB + all-MiniLM-L6-v2), a mandatory human decision gate,
> FastAPI REST endpoints with auth/RBAC, SQLite persistence with append-only
> audit, a Streamlit dashboard, and a pytest suite covering 12 required
> scenarios — all with simple, beginner-readable, commented code."

## 2. Tasks executed by Devin (with evidence)

| # | Task | Components delivered | Verification evidence |
|---|------|----------------------|-----------------------|
| 1 | Environment + project skeleton | `config.py`, `.env/.env.example`, `requirements.txt`, folder layout, `main.py`, `app.py` | Imports OK, `/health → {"status":"ok"}` |
| 2 | Synthetic data + evidence tools | `data/synthetic_cases.json`, `tools/common.py`, `transaction_tools.py`, `device_tools.py`, `customer_history_tools.py` | ok/not_found/unavailable envelopes verified live |
| 3 | Complaint intake agent | `agents/llm_client.py`, `agents/complaint_agent.py` | All 3 complaints classified; injection flagged; **real Gemini call verified** |
| 4 | Evidence + risk agents | `agents/transaction_agent.py`, `agents/risk_agent.py` | Differentiated indicator sets per case printed |
| 5 | Policy RAG | `rag/policies/*.md` (5 docs), `document_loader.py`, `embeddings.py`, `retriever.py`, `tools/policy_tools.py`, `agents/policy_agent.py` | 21 chunks indexed; citations include doc/version/section/chunk; **abstention verified**; **latest-version rule verified** (superseded v1.0 dropped) |
| 6 | Reporting agent | `agents/reporting_agent.py` | Routes: priority/duplicate/fraud-desk verified per case |
| 7 | LangGraph workflow + gate | `agents/human_review.py`, `orchestration/langgraph_workflow.py` | interrupt pause → resume → `routing_approved`; **9 SQLite checkpoints saved** |
| 8 | Google ADK workflow | `orchestration/google_adk_workflow.py` | SequentialAgent coordinators + BaseAgent stages; app-level gate verified |
| 9 | FastAPI + SQLite + audit | `database/models.py`, `database/db.py`, `audit/audit_service.py`, `api/schemas.py`, `api/security.py`, `api/routes.py`, `main.py` | Full TestClient lifecycle; **Swagger /docs live**; 5 audit events per case |
| 10 | Streamlit dashboard | `app.py` (6 screens) | Both servers health-checked live |
| 11 | Security hardening | global exception handler, startup policy indexing, `policy_retrieved` audit event | malformed JSON→422, outage→request_info, injection→flagged |
| 12 | Test suite | `tests/` — conftest + 5 files | **`38 passed in 61s`** |
| 13 | Framework comparison | `scripts/compare_frameworks.py` | Identical normalized reports on all 3 cases |

## 3. Code changes reviewed

Every file was read/verified after writing; verification was by **execution**,
not inspection alone: each phase ended with a real run (tool calls, workflow
runs, TestClient lifecycle, pytest) whose output is shown above.

## 4. Issues identified & resolved during execution

| Issue | How found | Fix |
|---|---|---|
| `tokenizers 1.0.0` removed `enable_truncation()` used by ChromaDB's ONNX embedder | Indexing crashed with AttributeError | Pinned `tokenizers==0.22.2` in requirements.txt |
| `langgraph_checkpoint` module gone in LangGraph 1.x | ModuleNotFoundError | Import from `langgraph.checkpoint.sqlite` |
| ADK `session.state` direct mutation doesn't persist | `analyst_id is required` error in review gate | Inject decision via `session_service.append_event` + `state_delta` |
| `f"routing_{decision}d"` → `"routing_rejectd"` | **pytest failure** | `STATUS_BY_DECISION` explicit map in both workflows |
| Exception handler registered before `app` existed | NameError on import | Moved below `FastAPI()` instantiation |
| Dead walrus line in `build_policy_query` | Self-review | Removed |

## 5. Scope honesty

- Evidence tools return **mock** data — labeled `fictional_data: true`, never
  presented as real banking connections.
- Gemini is used only for intake extraction/summaries; routing, indicators and
  reports are deterministic code (offline-testable via `use_llm=False`).
- The deprecated `SequentialAgent` is used because `Workflow` is not exported
  in google-adk 2.17.1; a DeprecationWarning is emitted but harmless.

## 6. Test evidence summary

```
pytest tests/  ->  38 passed, 2 warnings in 61.35s
compare_frameworks.py  ->  identical normalized report: True (x3 cases)
TestClient lifecycle   ->  401/403/409/422/201/200 all verified
```
