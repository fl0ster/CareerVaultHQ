"""Sources of jobs: the ``scrape_sources`` rows mirroring the job feed's sources (the
scraper service), plus the ``manual`` row of hand-entered jobs.

``sync_sources`` upserts a row per source the feed lists (``GET /v1/sources``) and copies its
health and run bookkeeping; a source that disappeared from the feed is kept (jobs reference
it) with ``module_error = NOT_IN_FEED``. ``enabled`` (default on) is kept across syncs;
which sources are scraped is configured on the scraper's config page.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.integrations.scraper.models import FeedSource
from app.models import ScrapeSource

MANUAL_SOURCE_KEY = "manual"
"""Key of the pseudo-source that hand-entered jobs belong to. It has a row (``jobs.source_id``
needs one) but is not a feed source, so it is hidden from the sources API."""

FEED_FIELDS = (
    "name",
    "url",
    "health",
    "module_error",
    "last_run_at",
    "last_success_at",
    "last_error",
    "last_scraped_count",
    "last_new_count",
    "next_scrape_at",
    "interval_seconds",
)
"""``ScrapeSource`` columns copied from the feed on every sync."""


def _ordered(query):
    return query.order_by(ScrapeSource.key)


def is_feed_source(row: ScrapeSource) -> bool:
    """False for the ``manual`` pseudo-source."""
    return row.key != MANUAL_SOURCE_KEY


def list_sources(session: Session) -> list[ScrapeSource]:
    return list(session.scalars(_ordered(select(ScrapeSource))).all())


def subscribed_sources(session: Session) -> list[ScrapeSource]:
    """Sources whose postings the feed sync ingests: enabled and offered by the feed."""
    return [
        row
        for row in session.scalars(
            _ordered(select(ScrapeSource).where(ScrapeSource.enabled.is_(True), ScrapeSource.key != MANUAL_SOURCE_KEY))
        )
        if row.module_error != ScrapeSource.NOT_IN_FEED
    ]


def get_source(session: Session, key: str) -> ScrapeSource | None:
    return session.scalar(select(ScrapeSource).where(ScrapeSource.key == key))


def manual_source(session: Session) -> ScrapeSource:
    """The ``manual`` row, created on first use (flushed, not committed)."""
    row = get_source(session, MANUAL_SOURCE_KEY)
    if row is None:
        row = ScrapeSource(key=MANUAL_SOURCE_KEY, name="Manual", url=None, enabled=False)
        session.add(row)
        session.flush()
    return row


def sync_sources(session: Session, feed: list[FeedSource]) -> list[ScrapeSource]:
    """Mirror ``feed`` (the scraper's source list) into the rows and return every row
    (ordered). Commits. A concurrent sync inserting the same key makes this one roll back
    and re-read what the winner committed."""
    rows = {row.key: row for row in session.scalars(select(ScrapeSource)).all()}
    offered = {source.key for source in feed}
    for source in feed:
        if source.key == MANUAL_SOURCE_KEY:
            continue
        row = rows.get(source.key)
        if row is None:
            row = ScrapeSource(key=source.key, enabled=True)
            session.add(row)
        for field in FEED_FIELDS:
            setattr(row, field, getattr(source, field))
    for key, row in rows.items():
        if key != MANUAL_SOURCE_KEY and key not in offered:
            row.module_error = ScrapeSource.NOT_IN_FEED
            row.health = ScrapeSource.HEALTH_BROKEN
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
    return list_sources(session)
