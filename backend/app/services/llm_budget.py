"""Each tenant's LLM allowance in the managed service (docs/managed-aws.md).

A tenant's ``plan`` (``Tenant.plan``) sets what it may spend on OpenRouter per period:

* ``free``: ``Settings.llm_monthly_limit_usd`` per UTC calendar month;
* ``unlimited``: no limit (the operator's own account, say).

``app.services.openrouter.ensure_available`` checks it before every call, against the spend
already recorded in ``openrouter_usage``. Calls already in flight can go over by their own
cost (cents). The OpenRouter key's own credit limit is the hard stop.

Self-hosted (``multitenant`` off), or with no limit set, nothing is checked and no query is
made.

Payments later: a paid plan is one more case in ``plan_limit`` and a webhook that sets
``Tenant.plan``; ``period`` is the one place to change for billing-anniversary months.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import OpenRouterUsage, Tenant, utcnow
from app.tenancy import current_tenant

PLAN_FREE = "free"
PLAN_UNLIMITED = "unlimited"
PLANS = (PLAN_FREE, PLAN_UNLIMITED)


def period(now: datetime) -> tuple[datetime, datetime]:
    """The allowance period containing ``now``: its UTC calendar month, ``[start, end)``."""
    start = now.astimezone(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    end = (start + timedelta(days=32)).replace(day=1)
    return start, end


def plan_limit(plan: str, settings: Settings) -> float | None:
    """USD per period for ``plan``; ``None`` means unlimited."""
    if not settings.multitenant or plan == PLAN_UNLIMITED:
        return None
    return settings.llm_monthly_limit_usd


@dataclass(frozen=True, slots=True)
class Allowance:
    plan: str
    limit: float | None
    """USD per period; ``None`` means unlimited."""
    used: float
    """USD spent so far this period."""
    resets_at: datetime

    @property
    def blocked(self) -> str | None:
        """Why no more calls may be made this period (shown to the user), or ``None``."""
        if self.limit is None or self.used < self.limit:
            return None
        return (
            f"This account's AI allowance for the month (${self.limit:.2f}) is used up. "
            f"It renews on {self.resets_at.day} {self.resets_at:%B} (UTC)."
        )


def tenant_plan(session: Session) -> str:
    """The current tenant's plan (``free`` when the tenant has no row, e.g. in tests)."""
    return session.scalar(select(Tenant.plan).where(Tenant.id == current_tenant.get())) or PLAN_FREE


def month_spend(session: Session, now: datetime | None = None) -> float:
    """What the current tenant spent on OpenRouter this period, in USD (all its calls,
    failed ones included: they can cost too)."""
    start, _ = period(now or utcnow())
    # The tenant filter is added by app.tenancy (and row-level security on Postgres).
    spent = session.scalar(select(func.coalesce(func.sum(OpenRouterUsage.cost), 0.0)).where(OpenRouterUsage.hour >= start))
    return float(spent or 0.0)


def allowance(session: Session, settings: Settings, now: datetime | None = None) -> Allowance:
    now = now or utcnow()
    plan = tenant_plan(session)
    return Allowance(plan=plan, limit=plan_limit(plan, settings), used=month_spend(session, now), resets_at=period(now)[1])


def blocked(session: Session, settings: Settings, now: datetime | None = None) -> str | None:
    """Why the current tenant may not call the LLM now, or ``None``. Without a limit to
    enforce, this makes no query at all."""
    if not settings.multitenant or settings.llm_monthly_limit_usd is None:
        return None
    return allowance(session, settings, now).blocked
