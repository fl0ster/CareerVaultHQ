"""Whether the LLM (OpenRouter) may be called right now, and the per-user allowance.

The LLM is unavailable when ``OPENROUTER_API_KEY`` is empty, or when the user's allowance is
used up. Usage comes from ``openrouter_usage``, which is kept per tenant, and each user owns
one tenant. While it is unavailable every LLM feature is off (``OpenRouterService`` refuses
the call, routes answer 503, background jobs are not queued) but the rest of the app works as
usual.

The allowance is a monthly cap in USD, which the user sets (off by default) and which starts
again from zero each calendar month (UTC). A deployment with a different kind of allowance
replaces the whole computation with ``set_status_policy``.

The check runs before each call, so calls already in flight when the allowance runs out (CV
generation runs a few at once) may overshoot it by their own usage.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import OpenRouterUsage, User, utcnow
from app.tenancy import current_tenant

Reason = Literal["no_key", "allowance_exhausted"]

NO_KEY_MESSAGE = "OPENROUTER_API_KEY is not set"


def month_start(now: datetime) -> datetime:
    """Start of ``now``'s calendar month (UTC): when the allowance last reset."""
    now = now.astimezone(UTC)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def next_month_start(now: datetime) -> datetime:
    """When the allowance resets next."""
    start = month_start(now)
    return start.replace(year=start.year + 1, month=1) if start.month == 12 else start.replace(month=start.month + 1)


def month_spend(session: Session, now: datetime | None = None) -> float:
    """The current tenant's OpenRouter spend (USD) since the start of this month."""
    since = month_start(now or utcnow())
    total = session.scalar(select(func.coalesce(func.sum(OpenRouterUsage.cost), 0.0)).where(OpenRouterUsage.hour >= since))
    return float(total or 0.0)


def tokens_used(session: Session) -> int:
    """Every LLM token the current tenant has used."""
    return int(session.scalar(select(func.coalesce(func.sum(OpenRouterUsage.total_tokens), 0))) or 0)


def current_user(session: Session) -> User | None:
    """The account owning the current tenant (none before the first sign-up)."""
    return session.scalar(select(User).where(User.tenant_id == current_tenant.get()))


def key_missing(settings: Settings) -> bool:
    """No OpenRouter key, while calls go to OpenRouter."""
    return not settings.openrouter_api_key and settings.llm_default_provider == "openrouter"


@dataclass(frozen=True, slots=True)
class LlmStatus:
    available: bool
    reason: Reason | None
    allowance_enabled: bool
    limit_usd: float | None
    spent_usd: float
    resets_at: datetime
    editable: bool
    """The user may change the allowance from Settings → Cost (``set_allowance``)."""
    message: str | None = None
    """Why the LLM is unavailable, for the user; ``None`` when it is available."""
    extra: dict[str, Any] = field(default_factory=dict)
    """Whatever else a custom status policy wants the client to see."""


StatusPolicy = Callable[[Session, Settings, datetime], LlmStatus]
"""Computes the current tenant's ``LlmStatus`` (session, settings, now)."""


def monthly_status(session: Session, settings: Settings, now: datetime) -> LlmStatus:
    """The default policy: the user's own monthly cap in USD. A missing key wins over it."""
    user = current_user(session)
    enabled = bool(user and user.llm_allowance_enabled and user.llm_allowance_usd is not None)
    limit = user.llm_allowance_usd if user else None
    spent = month_spend(session, now)
    resets = next_month_start(now)
    reason: Reason | None = None
    message: str | None = None
    if key_missing(settings):
        reason, message = "no_key", NO_KEY_MESSAGE
    elif enabled and spent >= (limit or 0.0):
        reason = "allowance_exhausted"
        message = (
            f"This month's LLM allowance (${limit or 0:.2f}) is used up: AI features are paused "
            f"until {resets.day} {resets:%b %Y} (UTC) or until the allowance is raised in Settings → Cost"
        )
    return LlmStatus(
        available=reason is None,
        reason=reason,
        allowance_enabled=enabled,
        limit_usd=limit,
        spent_usd=spent,
        resets_at=resets,
        editable=user is not None,
        message=message,
    )


_policy: StatusPolicy = monthly_status


def set_status_policy(policy: StatusPolicy | None) -> None:
    """Replace how the LLM status is computed (``None`` restores ``monthly_status``)."""
    global _policy
    _policy = policy or monthly_status


def llm_status(session: Session, settings: Settings, now: datetime | None = None) -> LlmStatus:
    """The LLM's availability for the current tenant."""
    return _policy(session, settings, now or utcnow())


def llm_available(session: Session, settings: Settings) -> bool:
    return llm_status(session, settings).available


class AllowanceNotEditable(Exception):
    """The allowance cannot be changed from the app (the status policy says it is not editable)."""


def set_allowance(session: Session, settings: Settings, *, enabled: bool, limit_usd: float | None) -> None:
    """Turn the current user's monthly allowance on or off and set its amount (committed). A
    ``None`` amount keeps the stored one, so switching the cap off and on restores it."""
    user = current_user(session)
    if user is None or not llm_status(session, settings).editable:
        raise AllowanceNotEditable
    if limit_usd is not None:
        user.llm_allowance_usd = limit_usd
    if enabled and user.llm_allowance_usd is None:
        raise ValueError("set the monthly amount to turn the allowance on")
    user.llm_allowance_enabled = enabled
    session.commit()


def require_llm(session: Session, settings: Settings) -> None:
    """For a route serving an LLM feature: 503 with the reason while the LLM is unavailable."""
    current = llm_status(session, settings)
    if not current.available:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, current.message)
