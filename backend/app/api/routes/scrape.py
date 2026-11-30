"""Fetching new jobs on demand, as a background job.

1. ``POST /api/scrape`` (optional JSON body ``{"source": "skillshot"}``; omit for every
   subscribed source) -> ``202`` with ``job_id`` and ``status_url``. The job asks the scraper
   service to scrape now (when it offers "run now"), waits for it and then syncs the job feed
   (``app.tasks.ingest.scrape``). A disabled source still runs when named here.
2. Poll ``GET /api/scrape/jobs/{job_id}`` until ``status`` is ``finished`` or ``failed``.
   On success ``result`` holds the sync summary: ``count`` postings read, ``new`` jobs
   created, ``duplicates`` already known and ``scrape_run_id`` of the sync's run.

The feed is also synced every ``feed_sync_interval_seconds`` by ``app.scheduler``.
"""

from __future__ import annotations

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from rq import Queue
from rq.exceptions import NoSuchJobError
from rq.job import Job
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_session
from app.queue import get_queue
from app.services.sources import get_source, is_feed_source, list_sources
from app.tasks.ingest import scrape

router = APIRouter()

JobStatus = Literal["queued", "started", "deferred", "finished", "failed", "stopped", "scheduled", "canceled"]

SCRAPE_TIMEOUT = 600


class ScrapeRequest(BaseModel):
    source: str | None = None
    """Source key (see ``GET /scrape/sources``). ``None`` runs every subscribed source."""


class ScrapeAccepted(BaseModel):
    job_id: str
    status: JobStatus
    source: str | None
    status_url: str


class ScrapeJobInfo(BaseModel):
    job_id: str
    status: JobStatus
    source: str | None = None
    enqueued_at: str | None = None
    started_at: str | None = None
    ended_at: str | None = None
    count: int | None = None
    """Postings read from the feed (set once the job has finished)."""
    new: int | None = None
    """Jobs created from them (set once the job has finished)."""
    duplicates: int | None = None
    """Postings whose link was already known."""
    scrape_run_id: int | None = None
    """Id of the ``scrape_runs`` row of the sync; jobs reference it via ``jobs.scrape_run_id``."""
    result: dict[str, Any] | None = None
    """Full sync summary (set once the job has finished)."""
    error: str | None = None


def _fetch_job(job_id: str, queue: Queue) -> Job:
    try:
        return Job.fetch(job_id, connection=queue.connection)
    except NoSuchJobError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown job") from exc


def _iso(value) -> str | None:
    return value.isoformat() if value else None


def _job_info(job: Job) -> ScrapeJobInfo:
    job_status = job.get_status(refresh=False)
    info = ScrapeJobInfo(
        job_id=job.id,
        status=job_status,
        source=job.meta.get("source"),
        enqueued_at=_iso(job.enqueued_at),
        started_at=_iso(job.started_at),
        ended_at=_iso(job.ended_at),
    )
    if job_status == "finished":
        result = job.return_value() or {}
        info.result = result
        info.count = result.get("count", 0)
        info.new = result.get("new")
        info.duplicates = result.get("duplicates")
        info.scrape_run_id = result.get("scrape_run_id")
    elif job_status == "failed":
        latest = job.latest_result()
        info.error = latest.exc_string if latest is not None else None
    return info


@router.get("/sources", response_model=list[str])
def scrape_sources(session: Annotated[Session, Depends(get_session)]) -> list[str]:
    """Keys of the job feed's sources (as of the last sync)."""
    return [row.key for row in list_sources(session) if is_feed_source(row)]


@router.post("", response_model=ScrapeAccepted, status_code=status.HTTP_202_ACCEPTED)
def start_scrape(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    queue: Annotated[Queue, Depends(get_queue)],
    session: Annotated[Session, Depends(get_session)],
    body: ScrapeRequest | None = None,
) -> ScrapeAccepted:
    """Queue a scrape-and-sync of one source (or all subscribed sources)."""
    source = body.source if body else None
    if source is not None:
        row = get_source(session, source)
        if row is None or not is_feed_source(row):
            available = ", ".join(r.key for r in list_sources(session) if is_feed_source(r))
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"unknown source {source!r}; available: {available}")

    job = queue.enqueue(
        scrape,
        source,
        job_id=uuid.uuid4().hex,
        job_timeout=SCRAPE_TIMEOUT,
        result_ttl=settings.job_result_ttl,
        failure_ttl=settings.job_result_ttl,
        meta={"source": source},
        description=f"scrape {source or 'all'}",
    )
    return ScrapeAccepted(
        job_id=job.id,
        status=job.get_status(refresh=False),
        source=source,
        status_url=str(request.url_for("scrape_job_status", job_id=job.id)),
    )


@router.get("/jobs/{job_id}", response_model=ScrapeJobInfo, name="scrape_job_status")
def job_status(job_id: str, queue: Annotated[Queue, Depends(get_queue)]) -> ScrapeJobInfo:
    """Current state of a scrape job; includes ``result`` and ``count`` once finished."""
    return _job_info(_fetch_job(job_id, queue))
