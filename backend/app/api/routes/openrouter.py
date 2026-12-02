"""OpenRouter: free-text chat (``POST /chat``), Jev decisions (``POST /decide``) and
spend aggregates for the Cost page (``GET /cost``), read from the hourly totals that
``app.services.openrouter`` keeps in ``openrouter_usage``.

Other routes/tasks should not go through HTTP; they use ``OpenRouterService`` directly.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from app import llm_calls
from app.db import get_session
from app.models import OpenRouterUsage
from app.services.openrouter import (
    OpenRouterError,
    OpenRouterNotConfigured,
    OpenRouterService,
    Usage,
    get_openrouter,
)

router = APIRouter()


class ChatMessage(BaseModel):
    role: str = Field(pattern="^(system|user|assistant)$")
    content: str


class UsageOut(BaseModel):
    cost: float | None
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None


class _RequestBase(BaseModel):
    prompt: str | None = None
    """Single user message; ignored when ``messages`` is given."""
    system: str | None = None
    messages: list[ChatMessage] | None = None
    model: str | None = None
    """Overrides the model configured in ``app.llm_calls``."""
    temperature: float | None = Field(default=None, ge=0, le=2)
    max_tokens: int | None = Field(default=None, ge=1)
    source: str | None = Field(default=None, max_length=128)
    """Optional label stored with the call; defaults to the route name."""


class ChatRequest(_RequestBase):
    pass


class ChatResponse(BaseModel):
    model: str
    text: str
    usage: UsageOut


class DecideRequest(BaseModel):
    """Jev Decisions API request (https://openrouter.ai/docs/guides/community/jev)."""

    state: str | dict[str, Any] | list[Any]
    """Content to judge, e.g. ``{"candidate_profile": ..., "job_description": ...}``."""
    questions: dict[str, dict[str, Any]] = Field(min_length=1)
    """Name -> question, e.g. ``{"type": "noul", "instructions": ..., "criteria": {...}}``."""
    model: str | None = None
    """Overrides ``OPENROUTER_DECISION_MODEL``."""
    extra: dict[str, Any] | None = None
    """Merged into the request body (``assets``, ``provider``, ``trace``, ...)."""
    source: str | None = Field(default=None, max_length=128)


class DecideResponse(BaseModel):
    model: str
    answers: dict[str, dict[str, Any]]
    usage: UsageOut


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


def _kwargs(payload: _RequestBase) -> dict[str, Any]:
    if payload.prompt is None and not payload.messages:
        raise HTTPException(422, "prompt or messages is required")
    return {
        "prompt": payload.prompt,
        "messages": [m.model_dump() for m in payload.messages] if payload.messages else None,
        "system": payload.system,
        "model": payload.model,
        "temperature": payload.temperature,
        "max_tokens": payload.max_tokens,
    }


def _usage(usage: Usage) -> UsageOut:
    return UsageOut(
        cost=usage.cost,
        prompt_tokens=usage.prompt_tokens,
        completion_tokens=usage.completion_tokens,
        total_tokens=usage.total_tokens,
    )


def _http_error(exc: OpenRouterError) -> HTTPException:
    if isinstance(exc, OpenRouterNotConfigured):
        return HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc))
    return HTTPException(status.HTTP_502_BAD_GATEWAY, str(exc))


@router.post("/chat", response_model=ChatResponse)
def chat(payload: ChatRequest, service: Annotated[OpenRouterService, Depends(get_openrouter)]) -> ChatResponse:
    try:
        result = service.chat(call=llm_calls.PLAYGROUND_CHAT, source=payload.source, **_kwargs(payload))
    except OpenRouterError as exc:
        raise _http_error(exc) from exc
    return ChatResponse(
        model=result.model,
        text=result.text,
        usage=_usage(result.usage),
    )


@router.post("/decide", response_model=DecideResponse)
def decide(payload: DecideRequest, service: Annotated[OpenRouterService, Depends(get_openrouter)]) -> DecideResponse:
    try:
        result = service.decide(
            state=payload.state,
            questions=payload.questions,
            call=llm_calls.PLAYGROUND_DECIDE,
            source=payload.source,
            model=payload.model,
            extra=payload.extra,
        )
    except OpenRouterError as exc:
        raise _http_error(exc) from exc
    return DecideResponse(
        model=result.model,
        answers=result.answers,
        usage=_usage(result.usage),
    )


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
