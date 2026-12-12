"""The job repository's schema.

- ``sources``: one row per source, as the scraper last reported it (``PUT
  /v1/ingest/sources/{key}``): health bookkeeping and the scraper's plan.
- ``postings``: the feed. ``id`` is the cursor: ``AUTOINCREMENT`` keeps it monotonic even
  after the newest rows are deleted, so a client cursor never skips a posting.
- ``posting_html``: the raw page of each posting, kept apart so scans of ``postings`` stay
  cheap (pages are ~0.1-1 MB each; on an SD card reading past them dominated every query).
- ``companies``: hiring companies by their deterministic key (``company_key``).
- ``llm_calls``: every OpenRouter call made for enrichment.
- ``state``: small key/value facts (``pruned_through``).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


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
    """Scheduled scrapes on/off (the scraper's config page). A disabled source's postings stay in the feed."""
    interval_seconds: Mapped[int | None] = mapped_column(Integer)
    """Time between scrapes of this source; ``None``: the scraper's default."""
    next_scrape_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    """When the scraper runs the source next."""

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


class Company(Base):
    """A hiring company. ``key`` is ``careervault_jobparse.text.company.company_key`` of its
    name, so every scraper (and the app) gives the same company the same id."""

    __tablename__ = "companies"

    key: Mapped[str] = mapped_column(String(256), primary_key=True)
    name: Mapped[str] = mapped_column(String(256))
    """Display name: the first spelling seen."""
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Posting(Base):
    __tablename__ = "postings"
    __table_args__ = (
        # The duplicate-offer check of every ingested page filters on both; with only the
        # single-column indexes SQLite walks all postings of the source.
        Index("ix_postings_source_company", "source_key", "company_key"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    """The feed cursor (monotonic, never reused)."""
    source_key: Mapped[str] = mapped_column(ForeignKey("sources.key"), index=True)
    link: Mapped[str] = mapped_column(String(2048), unique=True, index=True)
    title: Mapped[str | None] = mapped_column(Text)
    company_raw: Mapped[str | None] = mapped_column(Text)
    """The company string as parsed from the page."""
    company_key: Mapped[str | None] = mapped_column(ForeignKey("companies.key", ondelete="SET NULL"), index=True)
    description: Mapped[str | None] = mapped_column(Text)
    salary: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    work_mode: Mapped[str | None] = mapped_column(String(16))
    role_category: Mapped[str | None] = mapped_column(String(32), index=True)
    """Our role category (``careervault_jobparse.text.role_category.ROLE_CATEGORIES``), translated
    from the board's label or the title; set on every parsed posting."""
    role_category_raw: Mapped[str | None] = mapped_column(Text)
    """The board's own category label, before translation (``None`` when the page states none)."""
    parse_error: Mapped[str | None] = mapped_column(Text)
    """Why the page could not be parsed; such postings are kept (so the link is not
    fetched again) but never served by the feed."""
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    """Last scrape whose listing still had the link (``/v1/ingest/sources/{key}/seen``); retention prunes by this."""
    enrichment: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    """``{"technologies": [...], "interview_steps": [...]}`` once enriched."""
    enriched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    company: Mapped[Company | None] = relationship()
    page: Mapped[PostingHtml | None] = relationship(cascade="all, delete-orphan", passive_deletes=True)
    """The raw page (loaded on access: only ``include_html`` feeds need it)."""

    @property
    def html(self) -> str | None:
        return self.page.html if self.page is not None else None


class PostingHtml(Base):
    """The raw job page of a posting, in its own table: a row of ``postings`` that held it
    made every query reading a column stored after it walk the whole page."""

    __tablename__ = "posting_html"

    posting_id: Mapped[int] = mapped_column(ForeignKey("postings.id", ondelete="CASCADE"), primary_key=True)
    html: Mapped[str] = mapped_column(Text)


class LlmCall(Base):
    __tablename__ = "llm_calls"

    STATUS_PENDING = "pending"
    STATUS_OK = "ok"
    STATUS_FAILED = "failed"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    call: Mapped[str] = mapped_column(String(64))
    """Call name (``careervault_jobparse.enrich.llm``)."""
    source: Mapped[str | None] = mapped_column(String(128))
    model: Mapped[str] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(16), default=STATUS_PENDING)
    error: Mapped[str | None] = mapped_column(Text)
    cost: Mapped[float | None] = mapped_column(Float)
    total_tokens: Mapped[int | None] = mapped_column(Integer)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    generation_id: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class State(Base):
    __tablename__ = "state"

    PRUNED_THROUGH = "pruned_through"
    """Highest posting id ever pruned: a cursor below it may have missed postings."""

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
