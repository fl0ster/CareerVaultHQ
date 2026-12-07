"""Periodic work driven by the user's visits, in the managed service, which runs no scheduler.

While Pica is open, the SPA calls ``POST /api/activity`` (``app.api.routes.activity``). Each
call queues whatever is due for the current tenant:

* the feed sync, every ``feed_sync_interval_seconds``. The sync queues the scoring of what
  it brings (``app.tasks.ingest``).
* otherwise a catch-up scoring run, every ``evaluate_interval_seconds``. It is skipped while
  today's ``evaluation_daily_cap`` or the AI allowance is used up.
* the Gmail check, when its own plan (``gmail_monitor_settings.next_run_at``) says so.
* the cleanup, every ``cleanup_interval_seconds``.

The same scheduler classes as the self-hosted loop do the queueing. A mark per tenant and task
(``app.services.marks``, set for the interval) stands in for the loop's in-memory
``next_run_at``, so the throttle holds across API processes, Lambdas and restarts. A tenant who
stays away costs nothing.
"""

from __future__ import annotations

from rq import Queue
from sqlalchemy.orm import Session

from app.config import Settings
from app.scheduler.cleanup import CleanupScheduler
from app.scheduler.evaluation import EvaluationScheduler
from app.scheduler.feed import FeedSyncScheduler
from app.scheduler.gmail import GmailMonitorScheduler
from app.services import llm_budget, marks
from app.tasks.evaluate.evaluate import daily_quota_left
from app.tenancy import current_tenant

GMAIL_CHECK_SECONDS = 60
"""How often a visit looks at the Gmail monitor's own plan (one database read)."""

FEED, EVALUATE, GMAIL, CLEANUP = "feed", "evaluate", "gmail", "cleanup"


def visit_key(*parts: str) -> str:
    """A mark of the current tenant's visits."""
    return ":".join(("visit", current_tenant.get(), *parts))


def _due(task: str, seconds: int) -> bool:
    """Whether ``task`` is due, and if so, mark it done for the next ``seconds``."""
    return marks.claim(visit_key(task), seconds)


def _scoring_due(session: Session, settings: Settings) -> bool:
    if daily_quota_left(session, settings) == 0 or llm_budget.blocked(session, settings):
        return False  # nothing can be scored before tomorrow (or next month)
    return _due(EVALUATE, settings.evaluate_interval_seconds)


def run_due(session: Session, queue: Queue, settings: Settings) -> list[str]:
    """Queue the current tenant's periodic work that is due; returns what was queued."""
    started = []
    if _due(FEED, settings.feed_sync_interval_seconds) and FeedSyncScheduler(queue, settings).tick() == "enqueued":
        started.append(FEED)
        _due(EVALUATE, settings.evaluate_interval_seconds)  # the sync queues the scoring of what it brings
    elif _scoring_due(session, settings) and EvaluationScheduler(queue, settings).tick() == "enqueued":
        started.append(EVALUATE)
    if _due(GMAIL, GMAIL_CHECK_SECONDS) and GmailMonitorScheduler(queue, settings).tick() == "enqueued":
        started.append(GMAIL)
    if _due(CLEANUP, settings.cleanup_interval_seconds) and CleanupScheduler(queue, settings).tick() == "enqueued":
        started.append(CLEANUP)
    return started


def next_feed_sync_in() -> int | None:
    """Seconds until a visit queues the next feed sync; ``None`` when one is due now."""
    return marks.ttl(visit_key(FEED))
