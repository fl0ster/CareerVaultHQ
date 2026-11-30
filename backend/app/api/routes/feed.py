"""The job feed (the scraper service) as the Jobs page sees it.

``GET /api/feed`` reports the connection: whether the scraper answers, how the last sync went
and which sources recently missed postings (pruned while this app was not syncing). The Jobs
page only shows it when something is wrong (``ok`` is false).

``POST /api/feed/sync`` pulls new postings now (``app.tasks.ingest.ingest_postings``), the
same job the scheduler runs every ``feed_sync_interval_seconds``: when that one is already
queued or running, its id is returned instead of queuing a second sync. Follow it with
``GET /api/feed/sync/{job_id}``. Scraping itself (which sources, how often, run now) is
configured on the scraper's own config page.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from rq import Queue
from rq.exceptions import NoSuchJobError
from rq.job import Job
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_session
from app.integrations.scraper import ScraperClient, ScraperError, get_scraper
from app.models import FeedState
from app.queue import get_queue
from app.scheduler.common import fetch_job, free_job_id, is_active
from app.scheduler.feed import FEED_SYNC_JOB_ID, FEED_SYNC_TIMEOUT
from app.tasks.ingest import ingest_postings

router = APIRouter()
log = logging.getLogger(__name__)

TRUNCATION_NOTICE = timedelta(days=7)
"""How long a "postings were missed" notice stays up after the sync that noticed it."""

JobStatus = Literal["queued", "started", "deferred", "finished", "failed", "stopped", "scheduled", "canceled"]


def _utc(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


class Truncated(BaseModel):
    source: str
    at: datetime


class FeedStatus(BaseModel):
    ok: bool
    """Nothing to report: the scraper answers, the last sync succeeded, nothing was missed."""
    scraper_url: str
    managed: bool
    """A ``SCRAPER_TOKEN`` is configured (a managed service); else the bundled scraper."""
    reachable: bool
    error: str | None = None
    """Why the scraper could not be reached just now."""
    last_sync_at: datetime | None = None
    last_sync_error: str | None = None
    """Error of the last sync (``None`` when it succeeded)."""
    truncated: list[Truncated] = []
    """Sources whose postings were missed recently (the app was not syncing for longer than
    the feed keeps them)."""


class SyncJob(BaseModel):
    job_id: str
    status: JobStatus
    count: int | None = None
    """Postings read (once finished)."""
    new: int | None = None
    """Jobs created (once finished)."""
    error: str | None = None


@router.get("", response_model=FeedStatus)
def feed_status(
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    scraper: Annotated[ScraperClient, Depends(get_scraper)],
) -> FeedStatus:
    origin = session.get(FeedState, FeedState.ORIGIN)
    since = datetime.now(UTC) - TRUNCATION_NOTICE
    truncated = [
        Truncated(source=row.stream.removeprefix("postings:"), at=_utc(row.truncated_at))
        for row in session.scalars(
            select(FeedState).where(FeedState.stream.like("postings:%"), FeedState.truncated_at.is_not(None))
        )
        if _utc(row.truncated_at) >= since
    ]
    out = FeedStatus(
        ok=True,
        scraper_url=settings.scraper_url,
        managed=bool(settings.scraper_token),
        reachable=False,
        last_sync_at=_utc(origin.last_sync_at) if origin else None,
        last_sync_error=origin.last_error if origin else None,
        truncated=truncated,
    )
    try:
        scraper.meta()
        out.reachable = True
    except ScraperError as exc:
        out.error = str(exc)
    out.ok = out.reachable and out.last_sync_error is None and not truncated
    return out


def _sync_job(job: Job) -> SyncJob:
    job_status = job.get_status(refresh=False)
    out = SyncJob(job_id=job.id, status=job_status)
    if job_status == "finished":
        result = job.return_value() or {}
        out.count, out.new = result.get("count"), result.get("new")
    elif job_status == "failed":
        latest = job.latest_result()
        out.error = (latest.exc_string or "").strip().splitlines()[-1] if latest and latest.exc_string else "sync failed"
    return out


@router.post("/sync", response_model=SyncJob, status_code=status.HTTP_202_ACCEPTED)
def sync_now(
    settings: Annotated[Settings, Depends(get_settings)],
    queue: Annotated[Queue, Depends(get_queue)],
) -> SyncJob:
    """Pull new postings from the feed now (or follow the sync already under way)."""
    previous = fetch_job(queue, FEED_SYNC_JOB_ID)
    if is_active(previous):
        return _sync_job(previous)
    free_job_id(previous)
    job = queue.enqueue(
        ingest_postings,
        job_id=FEED_SYNC_JOB_ID,
        job_timeout=FEED_SYNC_TIMEOUT,
        result_ttl=settings.job_result_ttl,
        failure_ttl=settings.job_result_ttl,
        description="job feed sync",
        at_front=True,
    )
    return _sync_job(job)


@router.get("/sync/{job_id}", response_model=SyncJob)
def sync_status(job_id: str, queue: Annotated[Queue, Depends(get_queue)]) -> SyncJob:
    try:
        return _sync_job(Job.fetch(job_id, connection=queue.connection))
    except NoSuchJobError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown job") from exc
