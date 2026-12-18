"""Feed sync (``app.tasks.ingest.ingest_postings``) every ``feed_sync_interval_seconds``.

The scraper service decides when each source is scraped; this only pulls what it has
published since the last sync. Enqueued under a fixed RQ job id, so a slow sync is never
queued twice. Runs once at startup.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from rq import Queue
from rq.job import Job

from app.config import Settings, get_settings
from app.scheduler.common import EPOCH, fetch_job, free_job_id, is_active
from app.tasks.ingest import ingest_postings
from app.tenancy import tenant_job_id

log = logging.getLogger(__name__)

FEED_SYNC_JOB_ID = "scheduler-feed-sync"
"""Fixed RQ job id of the feed sync; only one can exist in the queue at a time."""
FEED_SYNC_TIMEOUT = 600


def enqueue_feed_sync(queue: Queue, settings: Settings, *, at_front: bool = False) -> tuple[Job, bool]:
    """Enqueue ``ingest_postings`` under ``FEED_SYNC_JOB_ID`` unless one is already active.

    Returns ``(job, enqueued)``: the new job, or the active one with ``enqueued`` false.
    """
    previous = fetch_job(queue, tenant_job_id(FEED_SYNC_JOB_ID))
    if is_active(previous):
        return previous, False
    free_job_id(previous)
    job = queue.enqueue(
        ingest_postings,
        job_id=tenant_job_id(FEED_SYNC_JOB_ID),
        job_timeout=FEED_SYNC_TIMEOUT,
        result_ttl=settings.job_result_ttl,
        failure_ttl=settings.job_result_ttl,
        description="job feed sync",
        at_front=at_front,
    )
    return job, True


class FeedSyncScheduler:
    """Enqueues ``ingest_postings`` every ``feed_sync_interval_seconds`` unless one is active.

    ``tick(now)`` returns ``"enqueued"``, ``"active"`` or ``"waiting"``.
    """

    def __init__(self, queue: Queue, settings: Settings | None = None) -> None:
        self.queue = queue
        self.settings = settings or get_settings()
        self.interval = timedelta(seconds=self.settings.feed_sync_interval_seconds)
        self.next_run_at: datetime = EPOCH

    def tick(self, now: datetime | None = None) -> str:
        now = now or datetime.now(UTC)
        if now < self.next_run_at:
            return "waiting"
        _, enqueued = enqueue_feed_sync(self.queue, self.settings)
        if not enqueued:
            return "active"
        self.next_run_at = now + self.interval
        log.info("Enqueued feed sync; next one in %s", self.interval)
        return "enqueued"
