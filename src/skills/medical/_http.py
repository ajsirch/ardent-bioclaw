"""Shared async HTTP client for all medical skills."""
from __future__ import annotations

import httpx

from src.config import get_settings

_DEFAULT_HEADERS = {
    "User-Agent": "ardent-bioclaw/0.1 (rare-disease research service; contact: ardent@example.com)",
    "Accept": "application/json",
}


def make_client(timeout: int | None = None) -> httpx.AsyncClient:
    settings = get_settings()
    t = timeout or settings.skill_timeout_seconds
    proxies: dict = {}
    if settings.https_proxy:
        proxies["https://"] = settings.https_proxy
    if settings.http_proxy:
        proxies["http://"] = settings.http_proxy
    return httpx.AsyncClient(
        timeout=t,
        headers=_DEFAULT_HEADERS,
        follow_redirects=True,
        mounts={k: httpx.AsyncHTTPTransport() for k in proxies} if proxies else {},
    )
