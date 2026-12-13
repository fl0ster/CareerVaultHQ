"""The Cost page: OpenRouter spend aggregates (``GET /api/openrouter/cost``), read from the
hourly totals that ``app.services.openrouter`` keeps in ``openrouter_usage``, and whether the
LLM is available with the monthly allowance (``GET /api/openrouter/status``,
``PUT /api/openrouter/allowance``; see ``app.services.llm_access``). Routes and tasks call
OpenRouter through ``OpenRouterService`` directly.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_session
from app.models import OpenRouterUsage
from app.services import llm_access

router = APIRouter()


Granularity = Literal["hour", "day", "week", "month"]


class CostBucket(BaseModel):
    bucket: datetime
    """Start of the period (UTC)."""
    cost: float
    cumulative_cost: float
    """Running total of ``cost`` over the buckets returned, oldest first."""
    calls: int
    total_tokens: int


class CostBreakdown(BaseModel):
    key: str
    cost: float
    calls: int
    total_tokens: int


class CostFacets(BaseModel):
    """Distinct values across *all* recorded usage, for the filter controls."""

    sources: list[str]
    models: list[str]
    kinds: list[str]
    statuses: list[str]


class CostReport(BaseModel):
    total_cost: float
    total_calls: int
    total_tokens: int
    prompt_tokens: int
    completion_tokens: int
    first_call_at: datetime | None
    """Start of the UTC hour of the first call (usage is kept per hour)."""
    last_call_at: datetime | None
    """Start of the UTC hour of the last call."""
    granularity: Granularity
    series: list[CostBucket]
    by_source: list[CostBreakdown]
    by_model: list[CostBreakdown]
    by_kind: list[CostBreakdown]
    facets: CostFacets


def _bucket_start(ts: datetime, granularity: Granularity) -> datetime:
    ts = ts.replace(tzinfo=UTC) if ts.tzinfo is None else ts.astimezone(UTC)
    ts = ts.replace(minute=0, second=0, microsecond=0)
    if granularity == "hour":
        return ts
    ts = ts.replace(hour=0)
    if granularity == "day":
        return ts
    if granularity == "week":
        return ts - timedelta(days=ts.weekday())
    return ts.replace(day=1)


def _next_bucket(start: datetime, granularity: Granularity) -> datetime:
    if granularity == "hour":
        return start + timedelta(hours=1)
    if granularity == "day":
        return start + timedelta(days=1)
    if granularity == "week":
        return start + timedelta(weeks=1)
    year, month = (start.year + 1, 1) if start.month == 12 else (start.year, start.month + 1)
    return start.replace(year=year, month=month)


_COST = func.coalesce(func.sum(OpenRouterUsage.cost), 0.0)
_CALLS = func.coalesce(func.sum(OpenRouterUsage.calls), 0)
_TOKENS = func.coalesce(func.sum(OpenRouterUsage.total_tokens), 0)


def _breakdown(session: Session, filters: list[ColumnElement[bool]], column) -> list[CostBreakdown]:
    rows = session.execute(select(column, _COST, _CALLS, _TOKENS).where(*filters).group_by(column)).all()
    out = [CostBreakdown(key=key, cost=cost, calls=calls, total_tokens=tokens) for key, cost, calls, tokens in rows]
    return sorted(out, key=lambda b: (-b.cost, -b.calls, b.key))


def _distinct(session: Session, column) -> list[str]:
    return list(session.scalars(select(column).distinct().order_by(column)).all())


@router.get("/cost", response_model=CostReport)
def cost_report(
    session: Annotated[Session, Depends(get_session)],
    source: str | None = None,
    kind: str | None = None,
    model: str | None = None,
    status_: Annotated[str | None, Query(alias="status")] = None,
    since: datetime | None = None,
    until: datetime | None = None,
    granularity: Granularity = "day",
) -> CostReport:
    """Spend of the filtered calls: totals, a time series with a running cumulative
    cost, and breakdowns by source / model / kind. Usage is kept per UTC hour, so
    ``since`` / ``until`` have hour precision (``since`` includes its whole hour) and so do
    the buckets; empty buckets between the first and last call are included so charts have
    a regular axis. Everything is summed in SQL over the small ``openrouter_usage`` table.
    """
    filters: list[ColumnElement[bool]] = []
    if source:
        filters.append(OpenRouterUsage.source == source)
    if kind:
        filters.append(OpenRouterUsage.kind == kind)
    if model:
        filters.append(OpenRouterUsage.model == model)
    if status_:
        filters.append(OpenRouterUsage.status == status_)
    if since:
        filters.append(OpenRouterUsage.hour >= _bucket_start(since, "hour"))
    if until:
        filters.append(OpenRouterUsage.hour < until)

    totals = session.execute(
        select(
            _COST,
            _CALLS,
            _TOKENS,
            func.coalesce(func.sum(OpenRouterUsage.prompt_tokens), 0),
            func.coalesce(func.sum(OpenRouterUsage.completion_tokens), 0),
            func.min(OpenRouterUsage.hour),
            func.max(OpenRouterUsage.hour),
        ).where(*filters)
    ).one()
    total_cost, total_calls, total_tokens, prompt_tokens, completion_tokens, first, last = totals

    # One row per hour from SQL; folding hours into days/weeks/months in Python keeps the
    # date math portable across SQLite and Postgres.
    per_bucket: dict[datetime, list[float]] = defaultdict(lambda: [0.0, 0, 0])
    hourly = select(OpenRouterUsage.hour, _COST, _CALLS, _TOKENS).where(*filters).group_by(OpenRouterUsage.hour)
    for hour, cost, calls, tokens in session.execute(hourly):
        bucket = per_bucket[_bucket_start(hour, granularity)]
        bucket[0] += cost
        bucket[1] += calls
        bucket[2] += tokens

    series: list[CostBucket] = []
    if per_bucket:
        running = 0.0
        current = min(per_bucket)
        end = max(per_bucket)
        while current <= end:
            cost, calls, tokens = per_bucket.get(current, (0.0, 0, 0))
            running += cost
            series.append(CostBucket(bucket=current, cost=cost, cumulative_cost=running, calls=calls, total_tokens=tokens))
            current = _next_bucket(current, granularity)

    return CostReport(
        total_cost=total_cost,
        total_calls=total_calls,
        total_tokens=total_tokens,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        first_call_at=_bucket_start(first, "hour") if first else None,
        last_call_at=_bucket_start(last, "hour") if last else None,
        granularity=granularity,
        series=series,
        by_source=_breakdown(session, filters, OpenRouterUsage.source),
        by_model=_breakdown(session, filters, OpenRouterUsage.model),
        by_kind=_breakdown(session, filters, OpenRouterUsage.kind),
        facets=CostFacets(
            sources=_distinct(session, OpenRouterUsage.source),
            models=_distinct(session, OpenRouterUsage.model),
            kinds=_distinct(session, OpenRouterUsage.kind),
            statuses=_distinct(session, OpenRouterUsage.status),
        ),
    )


class LlmStatusOut(BaseModel):
    available: bool
    """LLM features can be used; otherwise ``reason`` says why not."""
    reason: llm_access.Reason | None
    message: str | None
    """Why the LLM is unavailable, for the user."""
    allowance_enabled: bool
    monthly_limit_usd: float | None
    """Kept while the allowance is off."""
    spent_usd: float
    """Spend since the start of this calendar month (UTC)."""
    resets_at: datetime
    """When the month's spend starts again from zero."""
    editable: bool
    """The user may change the allowance (self-hosted); managed, an administrator sets it."""
    mode: llm_access.Mode
    """``monthly_usd`` (self-hosted: a monthly cap the user sets) or ``tokens`` (managed: tokens
    granted by an administrator, which never renew)."""
    tokens_granted: int | None
    """Managed: every LLM token the account may use."""
    tokens_used: int
    """Managed: every LLM token the account has used."""


def _status_out(current: llm_access.LlmStatus) -> LlmStatusOut:
    return LlmStatusOut(
        available=current.available,
        reason=current.reason,
        message=current.message,
        allowance_enabled=current.allowance_enabled,
        monthly_limit_usd=current.limit_usd,
        spent_usd=current.spent_usd,
        resets_at=current.resets_at,
        editable=current.editable,
        mode=current.mode,
        tokens_granted=current.tokens_granted,
        tokens_used=current.tokens_used,
    )


@router.get("/status", response_model=LlmStatusOut)
def llm_status(
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> LlmStatusOut:
    """Whether LLM features are available, and this month's spend against the allowance."""
    return _status_out(llm_access.llm_status(session, settings))


MAX_MONTHLY_LIMIT_USD = 100_000.0


class AllowanceIn(BaseModel):
    enabled: bool
    monthly_limit_usd: float | None = Field(default=None, gt=0, le=MAX_MONTHLY_LIMIT_USD)
    """``None`` keeps the stored amount; required to turn the allowance on the first time."""


@router.put("/allowance", response_model=LlmStatusOut)
def set_allowance(
    payload: AllowanceIn,
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> LlmStatusOut:
    """Turn the monthly allowance on or off and set its amount. ``403`` when it is not the
    user's to change (managed: an administrator sets it), ``422`` when turning it on without
    an amount."""
    try:
        llm_access.set_allowance(session, settings, enabled=payload.enabled, limit_usd=payload.monthly_limit_usd)
    except llm_access.AllowanceNotEditable as exc:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "the allowance is set by the administrator") from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    return _status_out(llm_access.llm_status(session, settings))
