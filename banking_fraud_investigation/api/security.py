"""api/security.py - Authentication + role-based authorization.

Model: static bearer tokens from .env -> {"user_id", "role"}.
    - Every protected endpoint requires "Authorization: Bearer <token>".
    - require_analyst additionally demands role == "analyst" - viewers
      (and anonymous callers) can never approve/reject a routing.
    - The reviewer identity recorded on decisions is the token's user_id,
      not anything a client could spoof in a request body.

How it connects: FastAPI dependencies injected in api/routes.py.
"""

from fastapi import Depends, Header, HTTPException

import config


def get_current_user(authorization: str | None = Header(default=None)) -> dict:
    """Resolve the Authorization header into an authenticated user.

    Output: {"user_id": ..., "role": "analyst" | "viewer"}
    Raises: 401 if the header is missing/malformed or the token unknown.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401,
                            detail="Missing or malformed Authorization header.")
    token = authorization.removeprefix("Bearer ").strip()
    user = config.API_TOKENS.get(token)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid token.")
    return user


def require_analyst(user: dict = Depends(get_current_user)) -> dict:
    """Gate dependency: only the analyst role may decide routings.

    Raises: 403 for authenticated non-analyst users.
    """
    if user["role"] != "analyst":
        raise HTTPException(status_code=403,
                            detail="Analyst role required for this action.")
    return user
