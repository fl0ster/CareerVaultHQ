"""Background jobs without Redis, for the serverless managed service (docs/managed-aws.md).

Enqueueing commits a ``background_jobs`` row (``app.models.BackgroundJob``, tenant-scoped)
and sends ``{"tenant", "job"}`` to SQS. The worker Lambda gets the message
(``app.api.routes.lambda_events``) and runs the job with ``run_message``.

``LambdaQueue`` and ``LambdaJob`` offer the part of RQ's ``Queue`` and ``Job`` the app uses.
Routes, tasks and the visit throttle therefore work unchanged on either backend
(``app.queue.get_queue`` picks one):

* ``enqueue``, ``fetch_job`` and ``get_job_ids``;
* ``get_status``, ``latest_result``, ``return_value`` and ``delete``;
* the fields ``meta``, ``description``, ``enqueued_at``, ``started_at`` and ``ended_at``.

Each job is one Lambda invocation. SQS caps how many run at once (the event source mapping's
maximum concurrency). A job's timeout is capped at ``worker_time_budget_seconds``, and the
Lambda's own limit enforces it. A message that comes back for a job still marked ``started``
means the worker died (time or memory): the job is failed, not run twice. Long tasks look at
``deadline_left()`` and stop in time.
"""

from __future__ import annotations

import json
import logging
import pickle
import time
import traceback
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Any

from rq.job import JobStatus
from rq.results import Result
from rq.utils import import_attribute
from sqlalchemy import delete, or_, select

from app.config import get_settings
from app.db import session_factory
from app.models import BackgroundJob
from app.tenancy import current_tenant, tenant_context

log = logging.getLogger(__name__)

DEFAULT_TIMEOUT = 180
"""RQ's default job timeout (seconds)."""
DEFAULT_RESULT_TTL = 500
"""RQ's default: how long a finished job's result is kept (seconds)."""
DEFAULT_FAILURE_TTL = 365 * 24 * 3600
"""RQ's default: how long a failed job is kept (seconds)."""
STOPPED = "WorkerStopped: the worker stopped before the job finished (out of time or memory)"
OPTIONS = ("job_timeout", "result_ttl", "failure_ttl", "meta", "description", "job_id", "at_front")

Sender = Callable[[dict[str, str]], None]

_current_job: ContextVar[str | None] = ContextVar("lambda_current_job", default=None)
_deadline: ContextVar[float | None] = ContextVar("lambda_job_deadline", default=None)


def current_job_id() -> str | None:
    """The id of the job running in this context, if any."""
    return _current_job.get()


def deadline_left() -> float | None:
    """Seconds the running job has left; ``None`` outside a Lambda job."""
    deadline = _deadline.get()
    return None if deadline is None else deadline - time.monotonic()


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:  # SQLite drops it; stored in UTC
        return value.replace(tzinfo=UTC)
    return value


@dataclass(frozen=True, slots=True)
class LambdaResult:
    """What ``Job.latest_result()`` gives in RQ: the outcome of the last run."""

    type: Result.Type
    return_value: Any = None
    exc_string: str | None = None


class LambdaJob:
    """A snapshot of a ``background_jobs`` row, read like an RQ ``Job``."""

    def __init__(self, row: BackgroundJob) -> None:
        self.id = row.id
        self.func_name = row.func
        self.args, self.kwargs = pickle.loads(row.payload)
        self.description = row.description
        self.meta = dict(row.meta or {})
        self.enqueued_at = _aware(row.enqueued_at)
        self.started_at = _aware(row.started_at)
        self.ended_at = _aware(row.ended_at)
        self.timeout = row.timeout
        self._status = row.status
        self._result = row.result
        self._exc_string = row.exc_string

    def __repr__(self) -> str:
        return f"LambdaJob({self.id!r}, {self._status})"

    def _refresh(self) -> None:
        with session_factory()() as session:
            row = session.get(BackgroundJob, self.id)
            if row is not None:
                self.__init__(row)

    def get_status(self, refresh: bool = True) -> JobStatus:
        if refresh:
            self._refresh()
        return JobStatus(self._status)

    def return_value(self, refresh: bool = False) -> Any:
        if refresh:
            self._refresh()
        return pickle.loads(self._result) if self._status == JobStatus.FINISHED and self._result else None

    def latest_result(self) -> LambdaResult | None:
        if self._status == JobStatus.FINISHED:
            return LambdaResult(Result.Type.SUCCESSFUL, return_value=self.return_value())
        if self._status == JobStatus.FAILED:
            return LambdaResult(Result.Type.FAILED, exc_string=self._exc_string)
        return None

    def delete(self) -> None:
        with session_factory()() as session:
            session.execute(delete(BackgroundJob).where(BackgroundJob.id == self.id))
            session.commit()


@lru_cache
def _sqs_client():
    import boto3  # the "aws" extra; only the serverless deployment needs it

    return boto3.client("sqs")


def sqs_sender(queue_url: str) -> Sender:
    def send(message: dict[str, str]) -> None:
        _sqs_client().send_message(QueueUrl=queue_url, MessageBody=json.dumps(message))

    return send


class LambdaQueue:
    """The job queue of the serverless deployment, with the interface of RQ's ``Queue`` the app uses."""

    connection = None
    """No Redis behind it."""

    def __init__(self, name: str, send: Sender) -> None:
        self.name = name
        self._send = send

    def enqueue(self, f: Callable[..., Any] | str, *args: Any, **kwargs: Any) -> LambdaJob:
        options = {key: kwargs.pop(key) for key in OPTIONS if key in kwargs}
        func = f if isinstance(f, str) else f"{f.__module__}.{f.__qualname__}"
        budget = get_settings().worker_time_budget_seconds
        row = BackgroundJob(
            id=options.get("job_id") or uuid.uuid4().hex,
            func=func,
            payload=pickle.dumps((args, kwargs)),
            description=options.get("description") or func.rsplit(".", 1)[-1],
            meta=options.get("meta") or {},
            status=JobStatus.QUEUED.value,
            timeout=min(int(options.get("job_timeout") or DEFAULT_TIMEOUT), budget),
            result_ttl=options.get("result_ttl"),
            failure_ttl=options.get("failure_ttl"),
            enqueued_at=_utcnow(),
        )
        with session_factory()() as session:
            # Like RQ, a job id in use is overwritten (callers first check that it is free).
            session.execute(delete(BackgroundJob).where(BackgroundJob.id == row.id))
            session.add(row)
            session.commit()
            job = LambdaJob(row)
        try:
            self._send({"tenant": current_tenant.get(), "job": job.id})
        except Exception:
            _finish(job.id, failed=True, exc_string=traceback.format_exc())
            raise
        return job

    def fetch_job(self, job_id: str) -> LambdaJob | None:
        """The current tenant's job ``job_id``; ``None`` if missing, another tenant's or expired."""
        with session_factory()() as session:
            row = session.scalar(select(BackgroundJob).where(BackgroundJob.id == job_id, _not_expired()))
            return LambdaJob(row) if row is not None else None

    def _jobs(self, status: JobStatus, limit: int | None = None) -> list[LambdaJob]:
        with session_factory()() as session:
            stmt = select(BackgroundJob).where(BackgroundJob.status == status.value).order_by(BackgroundJob.enqueued_at)
            return [LambdaJob(row) for row in session.scalars(stmt.limit(limit))]

    def get_job_ids(self) -> list[str]:
        """The current tenant's waiting jobs, oldest first."""
        return [job.id for job in self._jobs(JobStatus.QUEUED)]

    def queued_jobs(self, limit: int | None = None) -> list[LambdaJob]:
        return self._jobs(JobStatus.QUEUED, limit)

    def failed_jobs(self) -> list[LambdaJob]:
        return self._jobs(JobStatus.FAILED)

    def started_jobs(self) -> list[LambdaJob]:
        return self._jobs(JobStatus.STARTED)

    @property
    def count(self) -> int:
        return len(self.get_job_ids())


def _not_expired():
    return or_(BackgroundJob.expires_at.is_(None), BackgroundJob.expires_at > _utcnow())


def _finish(job_id: str, *, failed: bool, result: bytes | None = None, exc_string: str | None = None) -> None:
    now = _utcnow()
    with session_factory()() as session:
        row = session.get(BackgroundJob, job_id)
        if row is None:  # deleted while it ran
            return
        ttl = row.failure_ttl if failed else row.result_ttl
        ttl = (DEFAULT_FAILURE_TTL if failed else DEFAULT_RESULT_TTL) if ttl is None else ttl
        if not failed and ttl == 0:
            session.delete(row)  # RQ: result_ttl=0 keeps nothing
        else:
            row.status = (JobStatus.FAILED if failed else JobStatus.FINISHED).value
            row.ended_at = now
            row.result = result
            row.exc_string = exc_string
            row.expires_at = None if ttl < 0 else now + timedelta(seconds=ttl)
        session.commit()


@contextmanager
def _running(job_id: str, timeout: int) -> Iterator[None]:
    job_token = _current_job.set(job_id)
    deadline_token = _deadline.set(time.monotonic() + timeout)
    try:
        yield
    finally:
        _current_job.reset(job_token)
        _deadline.reset(deadline_token)


def run_message(message: dict[str, str]) -> str:
    """Run the job an SQS message names, as its tenant: ``finished``, ``failed``, ``stopped``
    (the worker died during an earlier delivery) or ``skipped`` (unknown or already done)."""
    tenant, job_id = message["tenant"], message["job"]
    with tenant_context(tenant):
        with session_factory()() as session:
            row = session.get(BackgroundJob, job_id)
            if row is None or row.status in (JobStatus.FINISHED, JobStatus.FAILED):
                return "skipped"
            if row.status == JobStatus.STARTED:
                log.error("Job %s (%s) stopped before it finished; failing it", job_id, row.func)
                session.commit()
                _finish(job_id, failed=True, exc_string=STOPPED)
                return "stopped"
            row.status, row.started_at = JobStatus.STARTED.value, _utcnow()
            func, payload, timeout = row.func, row.payload, row.timeout
            session.commit()
        args, kwargs = pickle.loads(payload)
        log.info("Job %s: %s", job_id, func)
        with _running(job_id, timeout):
            try:
                value = import_attribute(func)(*args, **kwargs)
            except Exception:
                log.exception("Job %s (%s) failed", job_id, func)
                _finish(job_id, failed=True, exc_string=traceback.format_exc())
                return "failed"
        _finish(job_id, failed=False, result=pickle.dumps(value))
        return "finished"


def purge_expired(now: datetime | None = None) -> int:
    """Delete the current tenant's jobs whose outcome expired; how many."""
    with session_factory()() as session:
        deleted = session.execute(delete(BackgroundJob).where(BackgroundJob.expires_at <= (now or _utcnow()))).rowcount
        session.commit()
    return deleted or 0
