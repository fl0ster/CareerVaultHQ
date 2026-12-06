"""The managed service's launch KPIs, counted from Pica's own tables. There are no
third-party analytics and no tracking in the browser (docs/managed-aws.md)::

    python -m app.services.kpis json     # a snapshot as CloudWatch metric data; the host pushes it hourly
    python -m app.services.kpis report   # the same as text; the weekly e-mail digest

Accounts, sign-ups and visits (``activity_days``) are global tables. Everything else is read
as each tenant in turn, because row-level security hides every other tenant's rows.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from rq import Queue
from rq.registry import FailedJobRegistry
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import session_factory
from app.models import (
    ActivityDay,
    Application,
    CandidateDetails,
    GeneratedCV,
    JobEvaluation,
    OpenRouterUsage,
    Tenant,
    User,
    WorkHistoryEntry,
    utcnow,
)
from app.services import llm_budget
from app.services.tenants import as_each_tenant, tenant_ids
from app.tasks.evaluate.evaluate import daily_quota_left


@dataclass(frozen=True, slots=True)
class Kpi:
    name: str
    """The CloudWatch metric name."""
    label: str
    unit: str
    """A CloudWatch unit: ``Count``, ``Percent``, ``Seconds`` or ``None`` (USD)."""


KPIS = [
    Kpi("Accounts", "Accounts", "Count"),
    Kpi("SignupSlotsLeft", "Sign-up places left", "Count"),
    Kpi("Signups24h", "Sign-ups, last 24 h", "Count"),
    Kpi("Signups7d", "Sign-ups, last 7 days", "Count"),
    Kpi("ActivatedPercent", "Accounts set up (work history + name)", "Percent"),
    Kpi("DailyActiveUsers", "Active today", "Count"),
    Kpi("WeeklyActiveUsers", "Active, last 7 days", "Count"),
    Kpi("MonthlyActiveUsers", "Active, last 30 days", "Count"),
    Kpi("StickinessPercent", "DAU / MAU", "Percent"),
    Kpi("Week1RetentionPercent", "Week-1 retention (sign-ups 7-13 days ago)", "Percent"),
    Kpi("JobsScored24h", "Jobs scored, last 24 h", "Count"),
    Kpi("CvsGenerated24h", "CVs generated, last 24 h", "Count"),
    Kpi("Applications24h", "Applications, last 24 h", "Count"),
    Kpi("LlmCost24hUsd", "AI spend, last 24 h ($)", "None"),
    Kpi("LlmCostMonthUsd", "AI spend, this month ($)", "None"),
    Kpi("LlmCostPerActiveUserUsd", "AI spend this month per monthly active user ($)", "None"),
    Kpi("TenantsAtDailyCap", "Accounts at today's scoring cap", "Count"),
    Kpi("TenantsOutOfAllowance", "Accounts out of AI allowance", "Count"),
    Kpi("OpenRouterFailurePercent", "Failed OpenRouter calls, last 24 h", "Percent"),
    Kpi("QueueDepth", "Jobs waiting in the queue", "Count"),
    Kpi("OldestQueuedJobSeconds", "Oldest waiting job (s)", "Seconds"),
    Kpi("FailedJobs", "Failed jobs (kept for an hour)", "Count"),
]


def _percent(part: float, whole: float) -> float:
    return round(100 * part / whole, 1) if whole else 0.0


def _activity(session: Session, today: date) -> tuple[int, int, int, dict[str, set[date]]]:
    """DAU, WAU, MAU, and each tenant's visit days of the last 30."""
    rows = session.execute(
        select(ActivityDay.tenant_id, ActivityDay.day).where(ActivityDay.day > today - timedelta(days=30))
    ).all()
    days: dict[str, set[date]] = {}
    for tenant_id, day in rows:
        days.setdefault(tenant_id, set()).add(day)

    def active(within: int) -> int:
        return sum(1 for visited in days.values() if any(d > today - timedelta(days=within) for d in visited))

    return active(1), active(7), active(30), days


def _week1_retention(signed_up: dict[str, datetime], visits: dict[str, set[date]], today: date) -> float:
    """Of the accounts that signed up 7 to 13 days ago, the share that came back on day 7 or later."""
    cohort = {t: c.date() for t, c in signed_up.items() if 7 <= (today - c.date()).days <= 13}
    back = sum(1 for t, start in cohort.items() if any(d >= start + timedelta(days=7) for d in visits.get(t, ())))
    return _percent(back, len(cohort))


def _tenant_counts(session: Session, settings: Settings, now: datetime) -> dict[str, float]:
    since = now - timedelta(hours=24)
    usage_24h = select(func.coalesce(func.sum(OpenRouterUsage.cost), 0.0), func.coalesce(func.sum(OpenRouterUsage.calls), 0))
    cost_24h, calls_24h = session.execute(usage_24h.where(OpenRouterUsage.hour >= since)).one()
    failed_24h = session.scalar(
        select(func.coalesce(func.sum(OpenRouterUsage.calls), 0)).where(
            OpenRouterUsage.hour >= since, OpenRouterUsage.status == OpenRouterUsage.STATUS_FAILED
        )
    )
    details = session.scalar(select(CandidateDetails).limit(1))
    activated = bool(session.scalar(select(func.count(WorkHistoryEntry.id)))) and bool(
        details and details.first_name.strip() and details.last_name.strip()
    )
    allowance = llm_budget.allowance(session, settings, now)
    return {
        "activated": float(activated),
        "jobs_scored": session.scalar(select(func.count(JobEvaluation.id)).where(JobEvaluation.created_at >= since)) or 0,
        "cvs": session.scalar(select(func.count(GeneratedCV.id)).where(GeneratedCV.created_at >= since)) or 0,
        "applications": session.scalar(select(func.count(Application.id)).where(Application.created_at >= since)) or 0,
        "cost_24h": float(cost_24h or 0.0),
        "cost_month": allowance.used,
        "calls_24h": float(calls_24h or 0),
        "failed_24h": float(failed_24h or 0),
        "at_cap": float(daily_quota_left(session, settings, now) == 0),
        "out_of_allowance": float(allowance.blocked is not None),
    }


def _queue(queue: Queue, now: datetime) -> dict[str, float]:
    oldest = 0.0
    if first := queue.get_jobs(0, 1):
        enqueued = first[0].enqueued_at
        if enqueued is not None:
            oldest = max(0.0, (now - (enqueued if enqueued.tzinfo else enqueued.replace(tzinfo=UTC))).total_seconds())
    return {
        "QueueDepth": float(queue.count),
        "OldestQueuedJobSeconds": round(oldest, 1),
        "FailedJobs": float(FailedJobRegistry(queue=queue).count),
    }


def snapshot(queue: Queue | None = None, settings: Settings | None = None, now: datetime | None = None) -> dict[str, float]:
    """Every KPI by its metric name (``KPIS``); ``SignupSlotsLeft`` only with ``max_tenants``."""
    settings = settings or get_settings()
    now = now or utcnow()
    today = now.astimezone(UTC).date()
    with session_factory()() as session:
        accounts = session.scalar(select(func.count(User.id))) or 0
        signed_up = dict(session.execute(select(Tenant.id, Tenant.created_at).join(User, User.tenant_id == Tenant.id)).all())
        dau, wau, mau, visits = _activity(session, today)
    signed_up = {t: c if c.tzinfo else c.replace(tzinfo=UTC) for t, c in signed_up.items()}

    totals: dict[str, float] = {}
    for _, session in as_each_tenant(tenant_ids()):
        for key, value in _tenant_counts(session, settings, now).items():
            totals[key] = totals.get(key, 0.0) + value

    kpis: dict[str, float] = {
        "Accounts": accounts,
        "Signups24h": sum(1 for c in signed_up.values() if c >= now - timedelta(hours=24)),
        "Signups7d": sum(1 for c in signed_up.values() if c >= now - timedelta(days=7)),
        "ActivatedPercent": _percent(totals.get("activated", 0), accounts),
        "DailyActiveUsers": dau,
        "WeeklyActiveUsers": wau,
        "MonthlyActiveUsers": mau,
        "StickinessPercent": _percent(dau, mau),
        "Week1RetentionPercent": _week1_retention(signed_up, visits, today),
        "JobsScored24h": totals.get("jobs_scored", 0),
        "CvsGenerated24h": totals.get("cvs", 0),
        "Applications24h": totals.get("applications", 0),
        "LlmCost24hUsd": round(totals.get("cost_24h", 0.0), 4),
        "LlmCostMonthUsd": round(totals.get("cost_month", 0.0), 4),
        "LlmCostPerActiveUserUsd": round(totals.get("cost_month", 0.0) / mau, 4) if mau else 0.0,
        "TenantsAtDailyCap": totals.get("at_cap", 0),
        "TenantsOutOfAllowance": totals.get("out_of_allowance", 0),
        "OpenRouterFailurePercent": _percent(totals.get("failed_24h", 0), totals.get("calls_24h", 0)),
    }
    if settings.max_tenants is not None:
        kpis["SignupSlotsLeft"] = max(0, settings.max_tenants - accounts)
    if queue is not None:
        kpis.update(_queue(queue, now))
    return kpis


def as_metric_data(kpis: dict[str, float]) -> list[dict]:
    """``kpis`` as the ``--metric-data`` of ``aws cloudwatch put-metric-data``."""
    return [{"MetricName": k.name, "Value": float(kpis[k.name]), "Unit": k.unit} for k in KPIS if k.name in kpis]


def report(kpis: dict[str, float], now: datetime | None = None) -> str:
    lines = [f"Pica KPIs, {(now or utcnow()):%Y-%m-%d %H:%M} UTC", ""]
    width = max(len(k.label) for k in KPIS)
    for k in KPIS:
        if k.name in kpis:
            value = kpis[k.name]
            shown = f"{value:.4f}" if k.unit == "None" else f"{value:g}"
            lines.append(f"{k.label:<{width}}  {shown}{'%' if k.unit == 'Percent' else ''}")
    return "\n".join(lines)


USAGE = "usage: python -m app.services.kpis json | report"


def main(argv: list[str]) -> int:
    if argv not in (["json"], ["report"]):
        print(USAGE, file=sys.stderr)
        return 2
    from app.db import init_db
    from app.queue import get_queue

    init_db()
    kpis = snapshot(get_queue())
    print(json.dumps(as_metric_data(kpis)) if argv == ["json"] else report(kpis))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
