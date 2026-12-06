"""Errors from the browser, in the managed service (``POST /api/client-errors``).

The SPA sends its uncaught errors and unhandled promise rejections here
(``frontend/src/shell/reportErrors.ts``). They are logged at ERROR, which reaches Sentry
(``app.observability``) and the CloudWatch error alarm. Nothing is stored. Self-hosted answers
404, and the SPA doesn't send them there anyway.
"""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from app.api.rate_limit import limited
from app.config import Settings, get_settings

log = logging.getLogger(__name__)

router = APIRouter()

MAX_CHARS = 4000
"""Message and stack are cut to this length before they are logged."""


class ClientError(BaseModel):
    message: str = Field(max_length=20_000)
    stack: str | None = Field(None, max_length=50_000)
    page: str | None = Field(None, max_length=500)
    """The SPA route (``location.hash``), never the full URL."""


@router.post("", status_code=status.HTTP_204_NO_CONTENT, dependencies=[limited("client-errors", 20, 60)])
def report(payload: ClientError, settings: Annotated[Settings, Depends(get_settings)]) -> Response:
    if not settings.multitenant:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "browser errors are only collected by the managed service")
    message = payload.message.strip()[:MAX_CHARS] or "(no message)"
    stack = (payload.stack or "").strip()[:MAX_CHARS]
    # Formatted here, not by logging: Sentry groups log events by their message, so each
    # distinct browser error becomes an issue of its own.
    log.error(f"Browser error on {payload.page or '?'}: {message}" + (f"\n{stack}" if stack else ""))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
