"""``cleanup_old_jobs``: RQ task the scheduler enqueues daily (see ``app.scheduler``)."""

from __future__ import annotations

from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from typing import Any

from app.config import get_settings
from app.db import session_factory
from app.services.cleanup import cleanup_old_jobs as _cleanup


def cleanup_old_jobs(max_age_days: int) -> dict[str, Any]:
    """Delete unprotected jobs / parse results older than ``max_age_days`` days. In the managed
    service, also the expired marks and (serverless) the tenant's expired background jobs."""
    older_than = datetime.now(UTC) - timedelta(days=max_age_days)
    with session_factory()() as session:
        summary = asdict(_cleanup(session, older_than))
    summary["older_than"] = summary["older_than"].isoformat()
    settings = get_settings()
    if settings.multitenant:
        from app.services import marks

        summary["marks"] = marks.purge()
    if settings.job_queue_url:
        from app.lambda_jobs import purge_expired

        summary["background_jobs"] = purge_expired()
    return summary
