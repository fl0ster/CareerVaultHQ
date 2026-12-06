"""A fixed-window rate limit per client IP. It covers the routes the internet reaches before
signing in (sign-in, sign-up) and the browser's error reports.

Only the managed service applies it. A self-hosted install answers as before. If Redis can't
be reached the request is let through, so the limiter never takes sign-in down. The client IP
comes from the reverse proxy (``X-Forwarded-For``, which uvicorn's ``--proxy-headers`` reads).
"""

from __future__ import annotations

import logging
import time
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, status
from redis.exceptions import RedisError
from rq import Queue

from app.config import Settings, get_settings
from app.queue import get_queue

log = logging.getLogger(__name__)


def limited(name: str, times: int, seconds: int) -> Any:
    """A route dependency allowing ``times`` requests per client IP every ``seconds``; 429
    with ``Retry-After`` beyond that."""

    def check(
        request: Request,
        settings: Annotated[Settings, Depends(get_settings)],
        queue: Annotated[Queue, Depends(get_queue)],
    ) -> None:
        if not settings.multitenant:
            return
        client = request.client.host if request.client else "unknown"
        now = int(time.time())
        key = f"ratelimit:{name}:{client}:{now // seconds}"
        try:
            with queue.connection.pipeline() as pipe:
                pipe.incr(key)
                pipe.expire(key, seconds)
                count, _ = pipe.execute()
        except RedisError as exc:
            log.warning("Rate limit %s not checked, Redis failed: %s", name, exc)
            return
        if count > times:
            retry_after = seconds - now % seconds
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "too many attempts: try again later",
                headers={"Retry-After": str(retry_after)},
            )

    return Depends(check)
