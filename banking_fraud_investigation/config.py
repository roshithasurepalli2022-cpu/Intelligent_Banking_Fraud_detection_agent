"""config.py - Central place that loads every setting from the .env file.

Why this file exists:
    - All other files read settings from here instead of calling
      os.getenv() everywhere. If a setting name changes, we fix it once.
    - Secrets (API keys, tokens) live ONLY in .env - never in source code.

How it connects: imported by agents, api/security.py, database/db.py, rag/*.
"""

import os
from dotenv import load_dotenv

# Reads the .env file in the project root and puts each KEY=VALUE
# into the process environment so os.getenv() can see it.
load_dotenv()

# ---- LLM settings ----
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

# ---- Local persistence paths ----
DATABASE_PATH = os.getenv("DATABASE_PATH", "./banking_fraud.db")
CHROMA_PATH = os.getenv("CHROMA_PATH", "./chroma_db")

# ---- Static dev tokens mapped to identities + roles ----
# "analyst" may approve/reject routing; "viewer" may only read.
# In production this would be real auth (OAuth/JWT); static tokens keep
# this beginner-friendly while still enforcing role-based access.
# The reviewer identity recorded on decisions comes from HERE (the
# authenticated token) - it is never trusted from request bodies.
API_TOKENS = {
    os.getenv("ANALYST_TOKEN", "dev-analyst-token"): {"user_id": "analyst-01", "role": "analyst"},
    os.getenv("VIEWER_TOKEN", "dev-viewer-token"): {"user_id": "viewer-01", "role": "viewer"},
}
