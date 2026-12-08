"""The ``sources`` rows that mirror the source modules, and their health bookkeeping."""

from __future__ import annotations

from datetime import UTC, datetime

from careervault_jobsources.sources import discover_sources
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from careervault_scraper.store import Source


def list_sources(session: Session) -> list[Source]:
    return list(session.scalars(select(Source).order_by(Source.key)))


def runnable_sources(session: Session) -> list[Source]:
    """Sources the scheduler runs on its own: enabled, with a usable module."""
    return list(
        session.scalars(select(Source).where(Source.module_error.is_(None), Source.enabled.is_(True)).order_by(Source.key))
    )


def sync_sources(session: Session) -> list[Source]:
    """Upsert a row per discovered module (rows whose module vanished are kept with
    ``module_error`` set, since postings reference them) and return every row. Commits."""
    discovered = {info.key: info for info in discover_sources()}
    rows = {row.key: row for row in session.scalars(select(Source))}
    for key, info in discovered.items():
        row = rows.get(key)
        if row is None:
            row = Source(key=key, consecutive_failures=0, enabled=True)
            session.add(row)
        row.name = info.name
        row.url = info.url
        row.module_error = info.error
    for key, row in rows.items():
        if key not in discovered:
            row.module_error = Source.MODULE_MISSING
    try:
        session.commit()
    except IntegrityError:  # a concurrent sync inserted the same key first
        session.rollback()
    return list_sources(session)


def apply_run_result(
    row: Source, *, ok: bool, error: str | None, scraped: int, new: int, now: datetime | None = None
) -> None:
    """Record the outcome of one scrape of ``row`` (the caller commits)."""
    now = now or datetime.now(UTC)
    row.last_run_at = now
    row.last_scraped_count = scraped
    row.last_new_count = new
    row.last_error = None if ok else (error or "failed")
    if ok:
        row.last_success_at = now
        row.consecutive_failures = 0
    else:
        row.consecutive_failures = (row.consecutive_failures or 0) + 1
