"""API key authentication middleware — Bearer token, constant-time comparison."""
from __future__ import annotations

import hmac

from fastapi import HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from src.config import get_settings

_bearer = HTTPBearer(auto_error=False)


async def require_api_key(request: Request) -> None:
    """FastAPI dependency — raises 401 if the Bearer token does not match SERVICE_API_KEY."""
    credentials: HTTPAuthorizationCredentials | None = await _bearer(request)
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization header. Use: Authorization: Bearer <API_KEY>",
            headers={"WWW-Authenticate": "Bearer"},
        )

    settings = get_settings()
    # hmac.compare_digest prevents timing attacks
    if not hmac.compare_digest(
        credentials.credentials.encode(),
        settings.service_api_key.encode(),
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key.",
            headers={"WWW-Authenticate": "Bearer"},
        )
