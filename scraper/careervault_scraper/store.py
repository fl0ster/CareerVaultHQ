"""The scraper's own SQLite schema (the postings live in the job repository).

- ``sources``: one row per source module (``careervault_jobsources.sources``), with health
  bookkeeping and the scheduler's plan. Pushed to the repository after every change.
- ``runs``: one row per scrape of one source.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def utcnow() -> datetime:
    return datetime.now(UTC)


def aware(value: datetime | None) -> datetime | None:
    """SQLite drops the tzinfo of ``DateTime(timezone=True)``; the stored values are UTC."""
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


class Base(DeclarativeBase):
    pass


class Source(Base):
    __tablename__ = "sources"

    HEALTH_UNKNOWN = "unknown"
    HEALTH_HEALTHY = "healthy"
    HEALTH_DEGRADED = "degraded"
    HEALTH_FAILING = "failing"
    HEALTH_BROKEN = "broken"
    FAILING_AFTER = 3
    MODULE_MISSING = "module not found"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    url: Mapped[str | None] = mapped_column(String(2048))
    module_error: Mapped[str | None] = mapped_column(Text)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    last_scraped_count: Mapped[int | None] = mapped_column(Integer)
    last_new_count: Mapped[int | None] = mapped_column(Integer)
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    """Scheduled scrapes on/off (config page). A disabled source's postings stay in the feed."""
    interval_seconds: Mapped[int | None] = mapped_column(Integer)
    """Time between scrapes of this source; ``None`` uses ``SCRAPER_INTERVAL_SECONDS``."""
    next_scrape_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    """When the scheduler runs the source next; ``None`` = plan it on the next tick."""

    @property
    def health(self) -> str:
        if self.module_error is not None:
            return self.HEALTH_BROKEN
        if self.last_run_at is None:
            return self.HEALTH_UNKNOWN
        if self.consecutive_failures >= self.FAILING_AFTER:
            return self.HEALTH_FAILING
        if self.consecutive_failures >= 1 or self.last_scraped_count == 0:
            return self.HEALTH_DEGRADED
        return self.HEALTH_HEALTHY


class Run(Base):
    __tablename__ = "runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_key: Mapped[str] = mapped_column(ForeignKey("sources.key"), index=True)
    status: Mapped[str] = mapped_column(String(16), default="running")
    """``running`` -> ``finished`` or ``failed``."""
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    scraped_count: Mapped[int] = mapped_column(Integer, default=0)
    new_count: Mapped[int] = mapped_column(Integer, default=0)
    duplicate_count: Mapped[int] = mapped_column(Integer, default=0)
    unfetched_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    """New links whose page could not be fetched (rate limit, errors): retried next run."""
    error: Mapped[str | None] = mapped_column(Text)
