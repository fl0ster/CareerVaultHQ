"""The user's visits in the managed service, which runs no scheduler (``app.scheduler.visit``).

* ``POST /api/activity``: the SPA calls this while Pica is open: when it opens, when the tab
  comes back into view, and every few minutes while it stays visible. The visit is counted,
  whatever periodic work is due is queued, and the summary of today is returned.
* ``GET /api/activity``: the same summary, without counting or queueing anything.

Both are 404 on a self-hosted install, whose scheduler does the periodic work.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from rq import Queue
from sqlalchemy.orm import Session

from app.api.routes.openrouter import AllowanceOut
from app.config import Settings, get_settings
from app.db import get_session
from app.queue import get_queue
from app.scheduler.visit import run_due
from app.services import activity

router = APIRouter()


class ActivitySummary(BaseModel):
    started: list[str]
    """What this visit queued: ``feed``, ``evaluate``, ``gmail``, ``cleanup``."""
    found_today: int
    scored_today: int
    strong_today: int
    daily_cap: int | None
    """Jobs scored automatically per day; ``None`` means no cap."""
    next_check_at: datetime | None
    """When a visit next looks for new jobs; ``None`` means on the next one."""
    allowance: AllowanceOut
    resting: str | None
    """Why nothing more gets scored today (the daily cap, or the month's AI allowance)."""


def _managed(settings: Annotated[Settings, Depends(get_settings)]) -> Settings:
    if not settings.multitenant:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "visits only drive the work in the managed service")
    return settings


def _summary(session: Session, queue: Queue, settings: Settings, started: list[str]) -> ActivitySummary:
    today = activity.today(session, queue.connection, settings)
    return ActivitySummary(
        started=started,
        found_today=today.found,
        scored_today=today.scored,
        strong_today=today.strong,
        daily_cap=today.daily_cap,
        next_check_at=today.next_check_at,
        allowance=AllowanceOut.of(today.allowance),
        resting=today.resting,
    )


@router.post("", response_model=ActivitySummary)
def visit(
    session: Annotated[Session, Depends(get_session)],
    queue: Annotated[Queue, Depends(get_queue)],
    settings: Annotated[Settings, Depends(_managed)],
) -> ActivitySummary:
    activity.record_visit(session, queue.connection)
    started = run_due(session, queue, settings)
    return _summary(session, queue, settings, started)


@router.get("", response_model=ActivitySummary)
def summary(
    session: Annotated[Session, Depends(get_session)],
    queue: Annotated[Queue, Depends(get_queue)],
    settings: Annotated[Settings, Depends(_managed)],
) -> ActivitySummary:
    return _summary(session, queue, settings, [])
