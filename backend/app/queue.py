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
    this queue, except the feed's evaluations (``feed_queue_for``). Tests override this with
    a fakeredis-backed queue."""
    return TenantQueue(get_settings().queue_name, connection=get_redis())


FEED_SUFFIX = "-feed"


def feed_queue_for(queue: Queue) -> Queue:
    """The low-priority queue next to ``queue`` (same class and Redis): the evaluations a feed
    sync queues, often dozens at once. The worker takes a job from it only while ``queue`` is
    empty, so CV generation and every other task never waits behind that backlog."""
    return type(queue)(f"{queue.name}{FEED_SUFFIX}", connection=queue.connection)


CHUNK = 500


def own_job_ids(queue: Queue, job_ids: list[str], tenant: str) -> list[str]:
    """The ``tenant``'s ids among ``job_ids``, reading only each job's meta, a chunk at a time."""
    own = []
    for start in range(0, len(job_ids), CHUNK):
        chunk = job_ids[start : start + CHUNK]
        with queue.connection.pipeline() as pipe:
            for job_id in chunk:
                pipe.hget(Job.key_for(job_id), "meta")
            metas = pipe.execute()
        for job_id, raw in zip(chunk, metas, strict=True):
            # Jobs from before tenants (no meta) are the default tenant's, as in ``job_tenant``.
            meta = queue.serializer.loads(raw) if raw else {}
            if meta.get("tenant", DEFAULT_TENANT) == tenant:
                own.append(job_id)
    return own
