"""``GET /api/queue``: what the background worker is doing right now.

Returns the job currently being processed (from RQ's started-job registries) and the jobs
still waiting, in the order the worker will pick them up: the main queue first, then the
feed's evaluations (``app.queue.feed_queue_for``), which the worker only takes while the
main queue is empty. Meant for cheap
polling by the UI, so only lightweight job metadata is returned (no results / HTML).
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from rq import Queue
from rq.job import Job
from rq.registry import StartedJobRegistry

from app.config import get_settings
from app.queue import feed_queue_for, get_queue, own_job_ids
from app.tenancy import current_tenant

router = APIRouter()


class QueueJob(BaseModel):
    job_id: str
    kind: str
    """Short task name, e.g. ``scrape``, ``parse_job``, ``compile_latex``."""
    description: str
    status: str
    enqueued_at: str | None = None
    started_at: str | None = None
    meta: dict[str, Any] = {}
    """Lightweight job details, e.g. ``title`` and ``company`` of a job being scored."""
    queue: Literal["main", "feed"] = "main"
    """``feed``: one of a feed sync's evaluations, run while nothing else is waiting."""


class QueueStatus(BaseModel):
    current: QueueJob | None
    pending: list[QueueJob]
    pending_count: int


def _iso(value) -> str | None:
    return value.isoformat() if value else None


def _kind(job: Job) -> str:
    # ``func_name`` is the dotted path (``app.tasks.ingest.ingest_postings``); keep the leaf.
    return (job.func_name or "job").rsplit(".", 1)[-1]


def _to_out(job: Job, queue: Literal["main", "feed"]) -> QueueJob:
    kind = _kind(job)
    description = job.description or kind
    # RQ's default description is the full call repr (``app.tasks...ingest_postings()``);
    # replace that with something readable.
    if description.startswith("app."):
        args = ", ".join(repr(a) for a in job.args) if job.args else ""
        description = f"{kind}({args})"
    return QueueJob(
        job_id=job.id,
        kind=kind,
        description=description,
        status=job.get_status(refresh=False) or "unknown",
        enqueued_at=_iso(job.enqueued_at),
        started_at=_iso(job.started_at),
        meta={k: v for k, v in (job.meta or {}).items() if isinstance(v, (str, int, float, bool))},
        queue=queue,
    )


@router.get("", response_model=QueueStatus)
def queue_status(queue: Annotated[Queue, Depends(get_queue)], limit: int = 50) -> QueueStatus:
    tenant = current_tenant.get() if get_settings().multitenant else None
    current: QueueJob | None = None
    pending: list[QueueJob] = []
    pending_count = 0
    for name, q in (("main", queue), ("feed", feed_queue_for(queue))):
        started_ids, pending_ids = StartedJobRegistry(queue=q).get_job_ids(), q.get_job_ids()
        if tenant is not None:
            started_ids, pending_ids = own_job_ids(q, started_ids, tenant), own_job_ids(q, pending_ids, tenant)
        # A single worker processes one job at a time; anything else here is a stale entry
        # from a crashed worker, which the registry cleans up on its own.
        if current is None:
            started = Job.fetch_many(started_ids, connection=q.connection)
            current = next((_to_out(j, name) for j in started if j is not None), None)
        room = max(0, limit - len(pending))
        fetched = Job.fetch_many(pending_ids[:room], connection=q.connection) if room else []
        pending += [_to_out(j, name) for j in fetched if j is not None]
        pending_count += len(pending_ids)
    return QueueStatus(current=current, pending=pending, pending_count=pending_count)
