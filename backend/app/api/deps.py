from __future__ import annotations

import hmac

from fastapi import Header, HTTPException, status

from app.config import get_settings


def require_token(authorization: str | None = Header(default=None)) -> None:
    """Optional bearer-token auth. Disabled when API_TOKEN is unset/empty."""
    token = get_settings().api_token
    expected = token.get_secret_value() if token else ""
    if not expected:
        return
    supplied = ""
    if authorization and authorization.lower().startswith("bearer "):
        supplied = authorization[7:].strip()
    if not hmac.compare_digest(supplied.encode(), expected.encode()):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid or missing API token",
                            headers={"WWW-Authenticate": "Bearer"})
