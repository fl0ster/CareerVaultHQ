"""The background job queue shared by the API (producer) and the worker (consumer).

Self-hosted and with docker compose: Redis and RQ. The serverless managed service has no
Redis: its jobs go through SQS and Postgres instead (``app.lambda_jobs``), behind the same
interface. ``get_queue`` picks the backend (``JOB_QUEUE_URL`` set: serverless).

Every job carries the tenant it was enqueued for and runs as that tenant (see
``app.tenancy``). RQ keeps it in ``meta["tenant"]``; ``background_jobs`` is tenant-scoped.
"""

from __future__ import annotations

from datetime import UTC, datetime
from functools import lru_cache
from typing import TYPE_CHECKING, Any

from redis import Redis
from rq import Queue, get_current_job
from rq.exceptions import NoSuchJobError
from rq.job import Job
from rq.registry import FailedJobRegistry

from app.config import get_settings
from app.tenancy import DEFAULT_TENANT, current_tenant, tenant_context

if TYPE_CHECKING:
    from app.lambda_jobs import LambdaJob, LambdaQueue


def job_tenant(job: Job) -> str:
    """The tenant ``job`` runs as (jobs enqueued before tenants existed: ``default``)."""
    return (job.meta or {}).get("tenant", DEFAULT_TENANT)


class TenantJob(Job):
    def perform(self) -> Any:
        with tenant_context(job_tenant(self)):
            return super().perform()


class TenantQueue(Queue):
    job_class = TenantJob

    def create_job(self, *args, meta: dict | None = None, **kwargs) -> Job:
        # Written last, so a caller's meta cannot pick another tenant.
        return super().create_job(*args, meta={**(meta or {}), "tenant": current_tenant.get()}, **kwargs)


def is_serverless(queue: Any) -> bool:
    from app.lambda_jobs import LambdaQueue

    return isinstance(queue, LambdaQueue)


def fetch_tenant_job(job_id: str, queue: Queue | LambdaQueue) -> Job | LambdaJob:
    """``Job.fetch``, except that another tenant's job is as unknown as a missing one."""
    if is_serverless(queue):
        job = queue.fetch_job(job_id)  # tenant-scoped already
        if job is None:
            raise NoSuchJobError(job_id)
        return job
    job = Job.fetch(job_id, connection=queue.connection)
    if job_tenant(job) != current_tenant.get():
        raise NoSuchJobError(job_id)
    return job


def current_job_id() -> str | None:
    """The id of the background job running in this context, on either backend."""
    from app.lambda_jobs import current_job_id as lambda_job_id

    if job_id := lambda_job_id():
        return job_id
    job = get_current_job()
    return job.id if job is not None else None


def queue_stats(queue: Queue | LambdaQueue, now: datetime | None = None) -> dict[str, float]:
    """The queue's depth, the age of its oldest waiting job (seconds) and its failed jobs.
    On the serverless backend: the current tenant's."""
    now = now or datetime.now(UTC)
    if is_serverless(queue):
        waiting = queue.queued_jobs()
        oldest = waiting[0].enqueued_at if waiting else None
        failed = len(queue.failed_jobs())
        depth = len(waiting)
    else:
        depth = queue.count
        head = queue.get_jobs(0, 1)
        oldest = head[0].enqueued_at if head else None
        failed = FailedJobRegistry(queue=queue).count
    if oldest is not None and oldest.tzinfo is None:
        oldest = oldest.replace(tzinfo=UTC)
    return {
        "depth": float(depth),
        "oldest_seconds": max(0.0, (now - oldest).total_seconds()) if oldest else 0.0,
        "failed": float(failed),
    }


@lru_cache
def get_redis() -> Redis:
    return Redis.from_url(get_settings().redis_url)


def get_queue() -> Queue | LambdaQueue:
    """FastAPI dependency. All background jobs (LaTeX compiles, scraping, parsing) go on
    this single queue. Tests override this with a fakeredis-backed queue."""
    settings = get_settings()
    if settings.job_queue_url:
        from app.lambda_jobs import LambdaQueue, sqs_sender

        return LambdaQueue(settings.queue_name, sqs_sender(settings.job_queue_url))
    return TenantQueue(settings.queue_name, connection=get_redis())
