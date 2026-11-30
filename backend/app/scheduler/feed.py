"""Feed sync (``app.tasks.ingest.ingest_postings``) every ``feed_sync_interval_seconds``.

The scraper service decides when each source is scraped; this only pulls what it has
published since the last sync. Enqueued under a fixed RQ job id, so a slow sync is never
queued twice. Runs once at startup.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from rq import Queue

from app.config import Settings, get_settings
from app.scheduler.common import EPOCH, fetch_job, free_job_id, is_active
from app.tasks.ingest import ingest_postings

log = logging.getLogger(__name__)

FEED_SYNC_JOB_ID = "scheduler-feed-sync"
"""Fixed RQ job id of the feed sync; only one can exist in the queue at a time."""
FEED_SYNC_TIMEOUT = 600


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
        previous = fetch_job(self.queue, FEED_SYNC_JOB_ID)
        if is_active(previous):
            return "active"
        free_job_id(previous)
        self.queue.enqueue(
            ingest_postings,
            job_id=FEED_SYNC_JOB_ID,
            job_timeout=FEED_SYNC_TIMEOUT,
            result_ttl=self.settings.job_result_ttl,
            failure_ttl=self.settings.job_result_ttl,
            description="job feed sync",
        )
        self.next_run_at = now + self.interval
        log.info("Enqueued feed sync; next one in %s", self.interval)
        return "enqueued"
