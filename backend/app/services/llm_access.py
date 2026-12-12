"""Whether the LLM (OpenRouter) may be called right now, and the per-user allowance.

The LLM is unavailable when ``OPENROUTER_API_KEY`` is empty, or when the user's allowance is
used up. Usage comes from ``openrouter_usage``, which is kept per tenant, and each user owns
one tenant. While it is unavailable every LLM feature is off (``OpenRouterService`` refuses
the call, routes answer 503, background jobs are not queued) but the rest of the app works as
usual. There are two kinds of allowance:

* self-hosted, a monthly cap in USD, which the user sets (off by default) and which starts
  again from zero each calendar month (UTC);
* managed (``MULTITENANT``), a token allowance (``User.llm_tokens_granted``) against every
  token the account has used. It never renews: the invite code sets the starting amount and
  only an administrator adds to it (``app.services.admin``).

The check runs before each call, so calls already in flight when the allowance runs out (CV
generation runs a few at once) may overshoot it by their own usage.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import OpenRouterUsage, User, utcnow
from app.tenancy import current_tenant

Reason = Literal["no_key", "allowance_exhausted"]
Mode = Literal["monthly_usd", "tokens"]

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


def total_cost(session: Session) -> float:
    """The current tenant's OpenRouter spend (USD), all time."""
    return float(session.scalar(select(func.coalesce(func.sum(OpenRouterUsage.cost), 0.0))) or 0.0)


def current_user(session: Session) -> User | None:
    """The account owning the current tenant (none before the first sign-up)."""
    return session.scalar(select(User).where(User.tenant_id == current_tenant.get()))


def can_edit_allowance(settings: Settings, user: User | None) -> bool:
    """Self-hosted, the user sets their own allowance. Managed, only an administrator grants
    tokens, from the admin console, never the user from their own settings."""
    return user is not None and not settings.multitenant


@dataclass(frozen=True, slots=True)
class LlmStatus:
    available: bool
    reason: Reason | None
    allowance_enabled: bool
    limit_usd: float | None
    spent_usd: float
    resets_at: datetime
    editable: bool
    mode: Mode = "monthly_usd"
    tokens_granted: int | None = None
    """Managed (``mode == "tokens"``): every token the account may use."""
    tokens_used: int = 0
    """Managed: every token the account has used."""

    @property
    def message(self) -> str | None:
        """Why the LLM is unavailable, for the user; ``None`` when it is available."""
        if self.reason == "no_key":
            return NO_KEY_MESSAGE
        if self.reason == "allowance_exhausted" and self.mode == "tokens":
            return (
                f"Your LLM token allowance ({self.tokens_granted or 0:,} tokens) is used up: AI features are paused "
                "until the administrator grants more"
            )
        if self.reason == "allowance_exhausted":
            resets = self.resets_at
            return (
                f"This month's LLM allowance (${self.limit_usd or 0:.2f}) is used up: AI features are paused "
                f"until {resets.day} {resets:%b %Y} (UTC) or until the allowance is raised in Settings → Cost"
            )
        return None


def llm_status(session: Session, settings: Settings, now: datetime | None = None) -> LlmStatus:
    """The LLM's availability for the current tenant. A missing key wins over the allowance."""
    now = now or utcnow()
    user = current_user(session)
    if settings.multitenant:
        return _token_status(session, settings, user, now)
    enabled = bool(user and user.llm_allowance_enabled and user.llm_allowance_usd is not None)
    limit = user.llm_allowance_usd if user else None
    spent = month_spend(session, now)
    reason: Reason | None = None
    if not settings.openrouter_api_key:
        reason = "no_key"
    elif enabled and spent >= (limit or 0.0):
        reason = "allowance_exhausted"
    return LlmStatus(
        available=reason is None,
        reason=reason,
        allowance_enabled=enabled,
        limit_usd=limit,
        spent_usd=spent,
        resets_at=next_month_start(now),
        editable=can_edit_allowance(settings, user),
    )


def _token_status(session: Session, settings: Settings, user: User | None, now: datetime) -> LlmStatus:
    """Managed: the account's token allowance, which never renews."""
    granted = user.llm_tokens_granted if user else 0
    used = tokens_used(session)
    reason: Reason | None = None
    if not settings.openrouter_api_key:
        reason = "no_key"
    elif used >= granted:
        reason = "allowance_exhausted"
    return LlmStatus(
        available=reason is None,
        reason=reason,
        allowance_enabled=True,
        limit_usd=None,
        spent_usd=month_spend(session, now),
        resets_at=next_month_start(now),
        editable=False,
        mode="tokens",
        tokens_granted=granted,
        tokens_used=used,
    )


def llm_available(session: Session, settings: Settings) -> bool:
    return llm_status(session, settings).available


class AllowanceNotEditable(Exception):
    """The allowance cannot be changed from the app (managed: an administrator sets it)."""


def set_allowance(session: Session, settings: Settings, *, enabled: bool, limit_usd: float | None) -> None:
    """Turn the current user's monthly allowance on or off and set its amount (committed). A
    ``None`` amount keeps the stored one, so switching the cap off and on restores it."""
    user = current_user(session)
    if not can_edit_allowance(settings, user):
        raise AllowanceNotEditable
    assert user is not None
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
