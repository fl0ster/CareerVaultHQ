"""Job sources: the ``scrape_sources`` rows mirroring the job feed's sources (the scraper
service; ``app.services.sources``).

``GET /api/sources`` syncs the rows with the feed first (when the scraper is reachable) and
returns them with their health and relevance for the latest candidate profile.
``PATCH /api/sources/{key}`` changes the user's subscription (``enabled``): the feed sync only
ingests postings of enabled sources. Scrape intervals and health belong to the scraper and
are read-only here. ``GET /api/sources/feed`` describes the feed connection itself.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import get_session
from app.integrations.scraper import ScraperClient, ScraperError, get_scraper
from app.integrations.scraper.models import Capabilities
from app.models import FeedState, ScrapeSource
from app.services.sources import (
    Relevance,
    get_source,
    is_feed_source,
    list_sources,
    source_relevance,
    sync_sources,
)

router = APIRouter()
log = logging.getLogger(__name__)


def _utc(value: datetime | None) -> datetime | None:
    """SQLite returns naive datetimes; they are UTC, so say so in the JSON."""
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


class SourceRelevance(BaseModel):
    job_count: int = 0
    evaluated_count: int = 0
    avg_match: float | None = None
    """Mean ``match_probability`` of the source's jobs against the latest profile."""
    good_match_share: float | None = None
    """Share (0-1) of evaluated jobs scored as a good match."""


class SourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    name: str
    url: str | None
    enabled: bool
    """The user's subscription: only enabled sources' postings are ingested."""
    module_error: str | None
    health: str
    """As reported by the scraper: ``unknown`` / ``healthy`` / ``degraded`` / ``failing`` /
    ``broken``."""
    last_run_at: datetime | None
    last_success_at: datetime | None
    last_error: str | None
    last_scraped_count: int | None
    last_new_count: int | None
    interval_seconds: int | None
    """How often the scraper scrapes the source (its setting; read-only here)."""
    next_scrape_at: datetime | None
    """When the scraper runs the source next."""
    truncated_at: datetime | None = None
    """Last sync at which the feed reported postings of this source missed (pruned while
    this app was not syncing)."""
    updated_at: datetime
    relevance: SourceRelevance = SourceRelevance()

    @field_validator("last_run_at", "last_success_at", "next_scrape_at", "updated_at", mode="after")
    @classmethod
    def _utc_fields(cls, value: datetime | None) -> datetime | None:
        return _utc(value)


class SourceUpdate(BaseModel):
    enabled: bool


class FeedStatus(BaseModel):
    scraper_url: str
    authenticated: bool
    """A ``SCRAPER_TOKEN`` is configured (a managed service requires one)."""
    reachable: bool
    version: str | None = None
    retention_days: int | None = None
    capabilities: Capabilities = Capabilities()
    error: str | None = None
    """Why the scraper could not be reached just now."""
    last_sync_at: datetime | None = None
    last_sync_error: str | None = None
    """Error of the last feed sync (``None`` when it succeeded)."""


def _truncated(session: Session) -> dict[str, datetime]:
    rows = session.scalars(select(FeedState).where(FeedState.stream.like("postings:%"), FeedState.truncated_at.is_not(None)))
    return {row.stream.removeprefix("postings:"): row.truncated_at for row in rows}


def _to_out(row: ScrapeSource, relevance: Relevance | None, truncated: dict[str, datetime]) -> SourceOut:
    out = SourceOut.model_validate(row)
    out.truncated_at = _utc(truncated.get(row.key))
    if relevance is not None:
        out.relevance = SourceRelevance(**relevance.__dict__)
    return out


@router.get("", response_model=list[SourceOut])
def get_sources(
    session: Annotated[Session, Depends(get_session)],
    scraper: Annotated[ScraperClient, Depends(get_scraper)],
) -> list[SourceOut]:
    """Every feed source (by key), synced with the scraper first; when it cannot be
    reached the last known state is returned (see ``GET /api/sources/feed``)."""
    try:
        rows = sync_sources(session, scraper.sources())
    except ScraperError as exc:
        log.warning("Could not sync sources from the scraper: %s", exc)
        rows = list_sources(session)
    relevance = source_relevance(session)
    truncated = _truncated(session)
    return [_to_out(row, relevance.get(row.id), truncated) for row in rows if is_feed_source(row)]


@router.get("/feed", response_model=FeedStatus)
def feed_status(
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    scraper: Annotated[ScraperClient, Depends(get_scraper)],
) -> FeedStatus:
    """The job feed connection: where it points, whether it answers, what it offers and how
    the last sync went."""
    origin = session.get(FeedState, FeedState.ORIGIN)
    out = FeedStatus(
        scraper_url=settings.scraper_url,
        authenticated=bool(settings.scraper_token),
        reachable=False,
        last_sync_at=_utc(origin.last_sync_at) if origin else None,
        last_sync_error=origin.last_error if origin else None,
    )
    try:
        meta = scraper.meta()
    except ScraperError as exc:
        out.error = str(exc)
        return out
    out.reachable = True
    out.version, out.retention_days, out.capabilities = meta.version, meta.retention_days, meta.capabilities
    return out


@router.patch("/{key}", response_model=SourceOut)
def update_source(key: str, payload: SourceUpdate, session: Annotated[Session, Depends(get_session)]) -> SourceOut:
    """Subscribe to (``enabled: true``) or unsubscribe from a source. A source subscribed
    again continues from its cursor; one never synced backfills the feed's retention."""
    row = get_source(session, key)
    if row is None or not is_feed_source(row):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown source")
    row.enabled = payload.enabled
    session.commit()
    session.refresh(row)
    return _to_out(row, source_relevance(session).get(row.id), _truncated(session))
