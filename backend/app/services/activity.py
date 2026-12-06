"""The managed service's visits (``POST /api/activity``).

Each visit is recorded in ``activity_days`` for the KPIs (``app.services.kpis``). This module
also builds the summary of what Pica did for the user today, which the forager magpie shows.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from redis import Redis
from sqlalchemy import func, or_, select
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import ActivityDay, JobEvaluation, JobParseResult, utcnow
from app.scheduler.visit import next_feed_sync_in, visit_key
from app.services import llm_budget
from app.tasks.evaluate.evaluate import scored_today
from app.tenancy import current_tenant

SESSION_GAP_SECONDS = 30 * 60
"""A visit this long after the previous one starts a new session."""


def _midnight(now: datetime) -> datetime:
    return now.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)


def record_visit(session: Session, redis: Redis, now: datetime | None = None) -> bool:
    """Count the visit in today's ``activity_days`` row. Returns whether it started a
    session. The database is only written on a new session or a new day."""
    today = (now or utcnow()).astimezone(UTC).date()
    session_key = visit_key("session")
    new_session = bool(redis.set(session_key, 1, nx=True, ex=SESSION_GAP_SECONDS))
    if not new_session:
        redis.expire(session_key, SESSION_GAP_SECONDS)
    new_day = bool(redis.set(visit_key("day", today.isoformat()), 1, nx=True, ex=26 * 3600))
    if new_session or new_day:
        _add_sessions(session, today, 1 if new_session else 0)
    return new_session


def _add_sessions(session: Session, day: date, sessions: int) -> None:
    dialect = session.get_bind().dialect.name
    insert = postgresql.insert if dialect == "postgresql" else sqlite.insert
    table = ActivityDay.__table__
    stmt = insert(table).values(tenant_id=current_tenant.get(), day=day, sessions=sessions)
    stmt = stmt.on_conflict_do_update(
        index_elements=["tenant_id", "day"], set_={"sessions": table.c.sessions + stmt.excluded.sessions}
    )
    session.execute(stmt)
    session.commit()


@dataclass(frozen=True, slots=True)
class Today:
    found: int
    """Jobs that arrived (or were added) today."""
    scored: int
    strong: int
    """Jobs scored today that are relevant and not excluded."""
    daily_cap: int | None
    next_check_at: datetime | None
    """When a visit queues the next feed sync; ``None``: on the next one."""
    allowance: llm_budget.Allowance
    resting: str | None
    """Why nothing more gets scored today, or ``None``."""


def today(session: Session, redis: Redis, settings: Settings, now: datetime | None = None) -> Today:
    now = now or utcnow()
    midnight = _midnight(now)
    found = session.scalar(select(func.count(JobParseResult.id)).where(JobParseResult.parsed_at >= midnight)) or 0
    strong = session.scalar(
        select(func.count(JobEvaluation.id)).where(
            JobEvaluation.created_at >= midnight,
            JobEvaluation.match_probability >= settings.relevant_job_threshold,
            JobEvaluation.work_mode_excluded.is_(False),
            or_(
                JobEvaluation.location_probability.is_(None),
                JobEvaluation.location_probability >= settings.location_match_threshold,
            ),
        )
    )
    scored = scored_today(session, now)
    cap = settings.evaluation_daily_cap if settings.multitenant else None
    allowance = llm_budget.allowance(session, settings, now)
    resting = allowance.blocked
    if resting is None and cap is not None and scored >= cap:
        resting = f"Today's {cap} jobs are scored. More tomorrow."
    wait = next_feed_sync_in(redis)
    return Today(
        found=found,
        scored=scored,
        strong=strong or 0,
        daily_cap=cap,
        next_check_at=now + timedelta(seconds=wait) if wait else None,
        allowance=allowance,
        resting=resting,
    )
