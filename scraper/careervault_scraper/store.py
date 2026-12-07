"""The scraper's own SQLite schema.

- ``sources``: one row per source module (``careervault_scraper.sources``), with health
  bookkeeping and the scheduler's plan.
- ``runs``: one row per scrape of one source.
- ``postings``: the feed. ``id`` is the cursor: ``AUTOINCREMENT`` keeps it monotonic even
  after the newest rows are deleted, so a client cursor never skips a posting.
- ``companies``: hiring companies by their deterministic key (``company_key``).
- ``llm_calls``: every OpenRouter call made for enrichment.
- ``state``: small key/value facts (``pruned_through``).
- ``admins``, ``admin_sessions``, ``login_failures``: the config page's accounts, which have
  nothing to do with the app's (``careervault_scraper.admin_auth``).
- ``settings_overrides``: settings changed on the config page (``careervault_scraper.overrides``).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, false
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
    """Scheduled scrapes on/off (config page). A disabled source's postings stay in the feed."""
    interval_seconds: Mapped[int | None] = mapped_column(Integer)
    """Time between scrapes of this source; ``None`` uses ``SCRAPER_INTERVAL_SECONDS``."""
    next_scrape_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    """When the scheduler runs the source next; ``None`` = plan it on the next tick."""
    run_requested: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    """"Run now": scrape it on the next pass, even when disabled."""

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
    __table_args__ = {"sqlite_autoincrement": True}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    """The feed cursor (monotonic, never reused)."""
    source_key: Mapped[str] = mapped_column(ForeignKey("sources.key"), index=True)
    run_id: Mapped[int | None] = mapped_column(ForeignKey("runs.id", ondelete="SET NULL"))
    link: Mapped[str] = mapped_column(String(2048), unique=True, index=True)
    html: Mapped[str | None] = mapped_column(Text)
    title: Mapped[str | None] = mapped_column(Text)
    company_raw: Mapped[str | None] = mapped_column(Text)
    """The company string as parsed from the page."""
    company_key: Mapped[str | None] = mapped_column(ForeignKey("companies.key", ondelete="SET NULL"), index=True)
    description: Mapped[str | None] = mapped_column(Text)
    salary: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    work_mode: Mapped[str | None] = mapped_column(String(16))
    parse_error: Mapped[str | None] = mapped_column(Text)
    """Why the page could not be parsed; such postings are kept (so the link is not
    fetched again) but never served by the feed."""
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    """Last scrape whose listing still had the link; retention prunes by this."""
    enrichment: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    """``{"technologies": [...], "interview_steps": [...]}`` once enriched."""
    enriched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    company: Mapped[Company | None] = relationship()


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


class Admin(Base):
    """An account of the config page. Created and reset only from outside the web
    (``admin_auth.reset_password``)."""

    __tablename__ = "admins"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AdminSession(Base):
    __tablename__ = "admin_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    """SHA-256 of the cookie's token: a leaked table signs nobody in."""
    admin_id: Mapped[int] = mapped_column(ForeignKey("admins.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class LoginFailure(Base):
    """Failed sign-ins per username in the current window, and the lock they led to."""

    __tablename__ = "login_failures"

    username: Mapped[str] = mapped_column(String(64), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, default=0)
    window_ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SettingOverride(Base):
    __tablename__ = "settings_overrides"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
