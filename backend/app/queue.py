"""Redis connection and RQ queue shared by the API (producer) and the worker (consumer).

Every job carries the tenant it was enqueued for (``meta["tenant"]``) and runs as that
tenant (see ``app.tenancy``)."""

from functools import lru_cache
from typing import Any

from redis import Redis
from rq import Queue
from rq.exceptions import NoSuchJobError
from rq.job import Job

from app.config import get_settings
from app.tenancy import DEFAULT_TENANT, current_tenant, tenant_context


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


def fetch_tenant_job(job_id: str, queue: Queue) -> Job:
    """``Job.fetch``, except that another tenant's job is as unknown as a missing one."""
    job = Job.fetch(job_id, connection=queue.connection)
    if job_tenant(job) != current_tenant.get():
        raise NoSuchJobError(job_id)
    return job


@lru_cache
def get_redis() -> Redis:
    return Redis.from_url(get_settings().redis_url)


def get_queue() -> Queue:
    """FastAPI dependency. All background jobs (LaTeX compiles, scraping, parsing) go on
    this single queue. Tests override this with a fakeredis-backed queue."""
    return TenantQueue(get_settings().queue_name, connection=get_redis())
