"""A fixed-window rate limit per client IP. It covers the routes the internet reaches before
signing in (sign-in, sign-up) and the browser's error reports.

Only the managed service applies it. A self-hosted install answers as before. The counts live
in the database (``app.services.marks``); if it fails, the request is let through, so the
limiter never takes sign-in down. The client IP is the connection's (which uvicorn's
``--proxy-headers`` takes from ``X-Forwarded-For``), or ``client_ip_header`` when the proxy in
front sets one it can vouch for (CloudFront's ``x-viewer-ip``).
"""

from __future__ import annotations

import logging
import time
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, status

from app.config import Settings, get_settings
from app.services import marks

log = logging.getLogger(__name__)


def client_ip(request: Request, settings: Settings) -> str:
    if settings.client_ip_header and (value := request.headers.get(settings.client_ip_header)):
        return value.strip()
    return request.client.host if request.client else "unknown"


def limited(name: str, times: int, seconds: int) -> Any:
    """A route dependency allowing ``times`` requests per client IP every ``seconds``; 429
    with ``Retry-After`` beyond that."""

    def check(request: Request, settings: Annotated[Settings, Depends(get_settings)]) -> None:
        if not settings.multitenant:
            return
        now = int(time.time())
        window_end = (now // seconds + 1) * seconds
        key = f"ratelimit:{name}:{client_ip(request, settings)}:{now // seconds}"
        try:
            count = marks.hit(key, window_end - now)
        except Exception as exc:  # noqa: BLE001 - never lock people out over the limiter
            log.warning("Rate limit %s not checked: %s", name, exc)
            return
        if count > times:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "too many attempts: try again later",
                headers={"Retry-After": str(window_end - now)},
            )

    return Depends(check)
