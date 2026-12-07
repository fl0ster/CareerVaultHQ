"""``GET /api/queue``: what the background worker is doing right now.

Returns the job currently being processed (from RQ's started-job registry) and the jobs
still waiting in the queue, in the order the worker will pick them up. Meant for cheap
polling by the UI, so only lightweight job metadata is returned (no results / HTML).

On the serverless backend (``app.lambda_jobs``) every job runs in a Lambda of its own: the
tenant's running and waiting jobs come from ``background_jobs``, and nobody waits in line
behind other users (``ahead`` stays ``None``).
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from rq import Queue
from rq.job import Job
from rq.registry import StartedJobRegistry

from app.config import get_settings
from app.queue import get_queue, is_serverless
from app.tenancy import DEFAULT_TENANT, current_tenant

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


class QueueStatus(BaseModel):
    current: QueueJob | None
    pending: list[QueueJob]
    pending_count: int
    ahead: int | None = None
    """Managed service: other users' jobs the worker picks up before your first waiting one
    (``None`` when nothing of yours waits, and always self-hosted)."""


def _iso(value) -> str | None:
    return value.isoformat() if value else None


def _kind(job: Job) -> str:
    # ``func_name`` is the dotted path (``app.tasks.ingest.ingest_postings``); keep the leaf.
    return (job.func_name or "job").rsplit(".", 1)[-1]


def _to_out(job: Job) -> QueueJob:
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
    )


CHUNK = 500


def _own_ids(queue: Queue, job_ids: list[str], tenant: str) -> list[str]:
    """The current tenant's ids among ``job_ids``, reading only each job's meta, a chunk at a time."""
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


def _serverless_status(queue, limit: int) -> QueueStatus:
    started, queued = queue.started_jobs(), queue.queued_jobs()
    return QueueStatus(
        current=_to_out(started[0]) if started else None,
        pending=[_to_out(job) for job in (started[1:] + queued)[:limit]],
        pending_count=len(started[1:]) + len(queued),
    )


@router.get("", response_model=QueueStatus)
def queue_status(queue: Annotated[Queue, Depends(get_queue)], limit: int = 50) -> QueueStatus:
    if is_serverless(queue):
        return _serverless_status(queue, limit)
    registry = StartedJobRegistry(queue=queue)
    started_ids, pending_ids = registry.get_job_ids(), queue.get_job_ids()
    ahead = None
    if get_settings().multitenant:
        tenant = current_tenant.get()
        queued_ids = pending_ids
        started_ids, pending_ids = _own_ids(queue, started_ids, tenant), _own_ids(queue, pending_ids, tenant)
        if pending_ids:
            ahead = queued_ids.index(pending_ids[0])
    started = Job.fetch_many(started_ids, connection=queue.connection)
    # A single worker processes one job at a time; anything else here is a stale entry
    # from a crashed worker, which the registry cleans up on its own.
    current = next((_to_out(j) for j in started if j is not None), None)

    pending = [_to_out(j) for j in Job.fetch_many(pending_ids[:limit], connection=queue.connection) if j is not None]
    return QueueStatus(current=current, pending=pending, pending_count=len(pending_ids), ahead=ahead)
