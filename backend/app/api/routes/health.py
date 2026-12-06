"""Health checks, reachable without signing in.

* ``GET /api/health``: the API process answers.
* ``GET /api/health/ready``: it can also do its work. That means the database answers, Redis
  answers, and at least one RQ worker is alive (a dead worker's registration expires within
  minutes). It returns 503 otherwise. The managed service's uptime check polls it
  (docs/managed-aws.md). Which check failed is logged, not returned.
"""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from rq import Queue, Worker
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_session
from app.queue import get_queue

log = logging.getLogger(__name__)

router = APIRouter()


class HealthResponse(BaseModel):
    status: str
    app: str
    version: str


class Readiness(BaseModel):
    status: str
    """``ok`` or ``unavailable``."""


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    settings = get_settings()
    return HealthResponse(status="ok", app=settings.app_name, version=settings.app_version)


@router.get("/health/ready", response_model=Readiness)
def ready(
    response: Response,
    session: Annotated[Session, Depends(get_session)],
    queue: Annotated[Queue, Depends(get_queue)],
) -> Readiness:
    failed = []
    try:
        session.execute(text("SELECT 1"))
    except Exception:
        log.exception("Readiness: the database does not answer")
        failed.append("database")
    try:
        queue.connection.ping()
        if not Worker.count(connection=queue.connection):
            failed.append("worker")
    except Exception:
        log.exception("Readiness: Redis does not answer")
        failed.append("redis")
    if failed:
        log.warning("Not ready: %s", ", ".join(failed))
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return Readiness(status="unavailable")
    return Readiness(status="ok")
