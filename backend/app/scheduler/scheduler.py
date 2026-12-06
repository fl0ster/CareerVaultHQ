"""Periodic jobs. Run with ``python -m app.scheduler.scheduler`` (see docker-compose).

The loop wakes up every ``SCHEDULER_SLEEP_SECONDS`` and lets each scheduled task decide
whether it is due. Tasks never run here; they are enqueued on the shared RQ queue and
executed by ``app.workers.worker``. Each scheduled task lives in its own module:

* :mod:`app.scheduler.evaluation` - catch-up ``evaluate_pending_jobs`` with backoff.
* :mod:`app.scheduler.cleanup` - daily ``cleanup_old_jobs``.
* :mod:`app.scheduler.feed` - ``ingest_postings`` (job feed sync) every few minutes.
* :mod:`app.scheduler.gmail` - ``check_rejection_mails`` while the Gmail monitor is on.

Self-hosted only. The managed service runs no scheduler: the same tasks are queued on each
user's visits (:mod:`app.scheduler.visit`), so a user who stays away costs nothing.
"""

from __future__ import annotations

import logging
import os
import time

from rq import Queue
from sqlalchemy import select

from app.config import get_settings
from app.db import init_db, session_factory
from app.models import Tenant
from app.queue import get_queue
from app.scheduler.cleanup import CLEANUP_JOB_ID, CLEANUP_TIMEOUT, CleanupScheduler
from app.scheduler.common import ACTIVE_STATUSES
from app.scheduler.common import aware as _aware
from app.scheduler.evaluation import EVALUATE_JOB_ID, EVALUATE_TIMEOUT, EvaluationScheduler
from app.scheduler.feed import FEED_SYNC_JOB_ID, FEED_SYNC_TIMEOUT, FeedSyncScheduler
from app.scheduler.gmail import GMAIL_JOB_ID, GmailMonitorScheduler
from app.tenancy import DEFAULT_TENANT, tenant_context

__all__ = [
    "ACTIVE_STATUSES",
    "CLEANUP_JOB_ID",
    "CLEANUP_TIMEOUT",
    "EVALUATE_JOB_ID",
    "EVALUATE_TIMEOUT",
    "GMAIL_JOB_ID",
    "FEED_SYNC_JOB_ID",
    "FEED_SYNC_TIMEOUT",
    "CleanupScheduler",
    "EvaluationScheduler",
    "FeedSyncScheduler",
    "GmailMonitorScheduler",
    "_aware",
    "list_tenants",
    "run_scheduler",
    "tick_all",
]

log = logging.getLogger(__name__)

SCHEDULER_SLEEP_SECONDS = int(os.getenv("SCHEDULER_SLEEP_SECONDS") or 60)


def list_tenants() -> list[str]:
    """Tenants to run the periodic jobs for: the registered ones in the managed service,
    else the single self-hosted one."""
    if not get_settings().multitenant:
        return [DEFAULT_TENANT]
    with session_factory()() as session:
        return list(session.scalars(select(Tenant.id).order_by(Tenant.id)))


def tick_all(queue: Queue, schedulers: dict[str, list]) -> None:
    """Tick every scheduled task of every tenant, as that tenant. ``schedulers`` keeps each
    tenant's instances (and so their backoff state) from one loop to the next."""
    for tenant in list_tenants():
        tenant_schedulers = schedulers.setdefault(
            tenant,
            [EvaluationScheduler(queue), CleanupScheduler(queue), FeedSyncScheduler(queue), GmailMonitorScheduler(queue)],
        )
        with tenant_context(tenant):
            for scheduled in tenant_schedulers:
                try:
                    scheduled.tick()
                except Exception:
                    log.exception("Scheduler error in %s (tenant %s)", type(scheduled).__name__, tenant)


def run_scheduler() -> None:
    if get_settings().multitenant:
        log.warning("The managed service runs no scheduler: users' visits queue the periodic work (app.scheduler.visit)")
        return
    init_db()  # the Gmail scheduler keeps its plan in the DB
    queue = get_queue()
    schedulers: dict[str, list] = {}
    while True:
        try:
            tick_all(queue, schedulers)
        except Exception:
            log.exception("Scheduler error listing the tenants")
        time.sleep(SCHEDULER_SLEEP_SECONDS)


if __name__ == "__main__":
    logging.basicConfig(level=logging.DEBUG if get_settings().debug else logging.INFO)
    log.info("Starting scheduler (every %ds)", SCHEDULER_SLEEP_SECONDS)
    run_scheduler()
