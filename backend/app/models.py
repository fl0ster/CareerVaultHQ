"""Database models."""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    and_,
)
from sqlalchemy.orm import Mapped, column_property, mapped_column, relationship

from app.db import Base
from app.tenancy import TenantMixin, current_tenant


def utcnow() -> datetime:
    return datetime.now(UTC)


def _default_occurred_at(context) -> datetime | None:
    """``utcnow`` for a recorded state; a planned round stays unscheduled (``NULL``)."""
    return None if context.get_current_parameters().get("planned") else utcnow()


class Tenant(Base):
    """A tenant: one user's data. Added with its user by ``app.services.auth.register``; the
    scheduler runs the periodic jobs of each (in the managed service). Not tenant-scoped
    itself; a self-hosted install has the one ``default`` tenant."""

    __tablename__ = "tenants"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class User(Base):
    """An account (``app.services.auth``), owning one tenant. Self-hosted there is one, created
    on the first visit for the ``default`` tenant; in the managed service each sign-up gets a
    tenant of its own. Not tenant-scoped: it is read before the tenant is known."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    """Lower case, as typed at sign-up."""
    password_hash: Mapped[str] = mapped_column(String(256))
    """``scrypt$n$r$p$<salt hex>$<hash hex>``."""
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    onboarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    """When the first-run setup wizard was finished; until then the app opens on the wizard."""
    llm_allowance_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", nullable=False)
    """Cap this user's OpenRouter spend per calendar month (UTC) at ``llm_allowance_usd``
    (``app.services.llm_access``). Off by default."""
    llm_allowance_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    """The monthly cap in USD; kept while the cap is off, so turning it back on restores it."""
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", nullable=False)
    """May open the admin console (managed service): invite codes, early-access requests and
    accounts. Granted from the server: ``python -m app.services.auth create-admin <username>``."""
    llm_tokens_granted: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    """Managed service: the LLM tokens this account may use in all (``app.services.llm_access``).
    Starts at its invite code's allowance; only an administrator adds to it, nothing resets it."""


class InviteCode(Base):
    """A single-use code that lets one person sign up to the managed service while it is invite
    only (``Settings.invite_only``), with the LLM tokens the new account starts with.
    Created in the admin console (``app.services.admin``). Not tenant-scoped."""

    __tablename__ = "invite_codes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    """Upper case, as shown (``XXXX-XXXX-XXXX``); sign-up normalises what is typed."""
    token_allowance: Mapped[int] = mapped_column(Integer, nullable=False)
    """``User.llm_tokens_granted`` of the account it creates."""
    note: Mapped[str | None] = mapped_column(String(256))
    """Who it is for, as the administrator noted it (an early-access e-mail, say)."""
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[str | None] = mapped_column(String(64))
    """Username of the administrator who generated it."""
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    used_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    used_by_username: Mapped[str | None] = mapped_column(String(64))
    """Kept when that account is deleted, so the code still shows who used it."""


class EarlyAccessRequest(Base):
    """An e-mail address left on the sign-up page ("Sign me up for early access") by someone
    without an invite code, for the administrator to invite. Not tenant-scoped."""

    __tablename__ = "early_access_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    """Lower case."""
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    invite_code_id: Mapped[int | None] = mapped_column(ForeignKey("invite_codes.id", ondelete="SET NULL"), index=True)
    """The code generated for this request in the admin console, if any."""


class UserSession(Base):
    """A signed-in browser. The cookie holds a random token; only its SHA-256 is stored, so the
    table leaks no usable session. Deleted on sign-out and on a password reset."""

    __tablename__ = "user_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)

    user: Mapped[User] = relationship()


class ScrapeSource(TenantMixin, Base):
    """One row per source the job feed (the scraper service) offers; ``key`` is the
    scraper's source key. Rows are mirrored from ``GET /v1/sources`` by
    ``app.services.sources.sync_sources`` and never deleted (``jobs`` reference them): a
    source the feed no longer offers is kept with ``module_error`` set. ``enabled``
    (default on) is kept across syncs; which sources are scraped is configured on the
    scraper's config page. The ``manual`` row holds hand-entered jobs and is not a feed source."""

    __tablename__ = "scrape_sources"
    __table_args__ = (Index("uq_scrape_sources_tenant_key", "tenant_id", "key", unique=True),)

    HEALTH_UNKNOWN = "unknown"
    HEALTH_BROKEN = "broken"
    NOT_IN_FEED = "not offered by the job feed"
    """``module_error`` of a row whose source the feed no longer lists."""

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(64))
    """The scraper's source key."""
    name: Mapped[str] = mapped_column(String(128))
    url: Mapped[str | None] = mapped_column(String(2048))
    """Listing page the scraper scrapes."""
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    """``False`` unsubscribes: the feed sync skips the source's postings."""
    module_error: Mapped[str | None] = mapped_column(Text)
    """The source's module problem on the scraper, or ``NOT_IN_FEED``."""
    health: Mapped[str] = mapped_column(String(16), default=HEALTH_UNKNOWN)
    """As reported by the scraper: ``unknown`` / ``healthy`` / ``degraded`` / ``failing`` /
    ``broken``."""
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    last_scraped_count: Mapped[int | None] = mapped_column(Integer)
    last_new_count: Mapped[int | None] = mapped_column(Integer)
    interval_seconds: Mapped[int | None] = mapped_column(Integer)
    """How often the scraper scrapes the source."""
    next_scrape_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    jobs: Mapped[list[Job]] = relationship(back_populates="source")


class FeedState(TenantMixin, Base):
    """Cursor of one stream of the job feed: ``postings:<source key>|<role category>`` (one
    per source and category, so subscribing to a source or opting in to a category backfills
    it on its own). The ``origin`` row remembers which scraper (``Settings.scraper_url``)
    the cursors and posting ids belong to."""

    __tablename__ = "feed_state"

    ORIGIN = "origin"
    POSTINGS_PREFIX = "postings:"

    @staticmethod
    def postings(source_key: str, category: str | None = None) -> str:
        stream = f"{FeedState.POSTINGS_PREFIX}{source_key}"
        return f"{stream}|{category}" if category else stream

    @staticmethod
    def source_of(stream: str) -> str:
        """The source key of a ``postings:`` stream."""
        return stream.removeprefix(FeedState.POSTINGS_PREFIX).split("|", 1)[0]

    tenant_id: Mapped[str] = mapped_column(String(64), default=lambda: current_tenant.get(), primary_key=True)
    stream: Mapped[str] = mapped_column(String(128), primary_key=True)
    cursor: Mapped[int] = mapped_column(Integer, default=0)
    value: Mapped[str | None] = mapped_column(Text)
    """The scraper URL, on the ``origin`` row."""
    last_error: Mapped[str | None] = mapped_column(Text)
    """Error of the last sync (``None`` when it succeeded); kept on the ``origin`` row."""
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    truncated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    """Last sync at which the feed said this cursor had missed pruned postings."""


class ScrapeRun(TenantMixin, Base):
    """One feed sync (``app.tasks.ingest.ingest_postings``); ``jobs`` reference the sync
    that brought them in, and its ``started_at`` dates them for ``app.services.cleanup``."""

    __tablename__ = "scrape_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    rq_job_id: Mapped[str | None] = mapped_column(String(64), index=True)
    source_id: Mapped[int | None] = mapped_column(ForeignKey("scrape_sources.id", ondelete="SET NULL"), index=True)
    """Source the run was limited to; ``None`` means every enabled source."""
    status: Mapped[str] = mapped_column(String(16), default="running")
    """``running`` -> ``finished`` (some sources may still have failed) or ``failed``."""
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    scraped_count: Mapped[int] = mapped_column(Integer, default=0)
    """Total listings returned by the scrapers."""
    new_count: Mapped[int] = mapped_column(Integer, default=0)
    """Listings not seen before and inserted into ``jobs``."""
    duplicate_count: Mapped[int] = mapped_column(Integer, default=0)
    """Listings whose link was already in ``jobs``."""
    failed_sources: Mapped[str | None] = mapped_column(Text)
    """Comma separated names of sources that raised."""
    error: Mapped[str | None] = mapped_column(Text)

    source: Mapped[ScrapeSource | None] = relationship()
    jobs: Mapped[list[Job]] = relationship(back_populates="scrape_run")


class Job(TenantMixin, Base):
    """A scraped job listing. ``link`` identifies the job across runs."""

    __tablename__ = "jobs"
    __table_args__ = (Index("uq_jobs_tenant_link", "tenant_id", "link", unique=True),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    link: Mapped[str] = mapped_column(String(2048))
    source_id: Mapped[int] = mapped_column(ForeignKey("scrape_sources.id", ondelete="RESTRICT"), index=True, nullable=False)
    """The ``ScrapeSource`` (feed source, or ``manual``) the job came from."""
    html: Mapped[str | None] = mapped_column(Text, deferred=True)
    """Raw HTML of the job page (``None`` unless ``feed_include_html``); for a manual job,
    the entered fields as JSON (``app.tasks.parse.manual``). Deferred: whole pages, read
    only when a single job needs them, never by the lists."""
    has_html: Mapped[bool] = column_property(and_(html.is_not(None), html != ""))
    """``html`` is not empty, computed in SQL so lists do not load the pages."""
    scrape_run_id: Mapped[int] = mapped_column(ForeignKey("scrape_runs.id", ondelete="SET NULL"), index=True, nullable=True)
    """Feed sync that brought the job in (its ``started_at`` dates the job)."""

    source: Mapped[ScrapeSource] = relationship(back_populates="jobs")
    scrape_run: Mapped[ScrapeRun | None] = relationship(back_populates="jobs")


class PendingJobParseRun(TenantMixin, Base):
    """A request to parse one manually entered ``Job`` (feed jobs arrive parsed). Created
    by ``POST /api/jobs/manual``; the parse task flips ``status`` and records ``parsed_at``."""

    __tablename__ = "pending_job_parse_runs"

    STATUS_NOT_STARTED = "NOT_STARTED"
    STATUS_COMPLETED = "COMPLETED"
    STATUS_FAILED = "FAILED"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True, nullable=False)
    rq_job_id: Mapped[str | None] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(16), default=STATUS_NOT_STARTED, index=True)
    """``NOT_STARTED`` -> ``COMPLETED`` (or ``FAILED`` when the parser raised)."""
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    parsed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    """When the parse task finished (``None`` while ``NOT_STARTED``)."""
    error: Mapped[str | None] = mapped_column(Text)

    job: Mapped[Job] = relationship()


class JobParseResult(TenantMixin, Base):
    """Structured data of a ``Job``: from the job feed (parsed by the scraper) or from the
    manual parse. One row per job."""

    __tablename__ = "job_parse_results"
    # No ON DELETE: SET NULL would null tenant_id too (companies are never deleted).
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "company_id"], ["companies.tenant_id", "companies.id"], name="fk_job_parse_results_company"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), unique=True, index=True, nullable=False)
    feed_posting_id: Mapped[int | None] = mapped_column(Integer, index=True)
    """Id of the posting in the job feed (``None`` for manual jobs); enrichment of a feed
    job is requested from the scraper by this id."""
    title: Mapped[str | None] = mapped_column(String(512))
    """Job title."""
    company_id: Mapped[str | None] = mapped_column(String(256), index=True)
    """The ``Company`` (its deterministic key; ``None`` when no company was named)."""
    description: Mapped[str | None] = mapped_column(Text)
    """Plain-text job description."""
    interview_steps: Mapped[list[dict] | None] = mapped_column(JSON)
    """Interview rounds the description states, extracted by the LLM pipeline of
    ``pica_jobparse.enrich.extract_interview_steps`` (by the scraper for feed jobs):
    ``[{"number": 1, "title": "HR call", "duration_minutes": 30}, ...]``. ``[]`` when the
    description states none, ``None`` when the extraction did not run or failed. A new
    ``Application`` for the job starts with these as planned rounds."""
    technologies: Mapped[list[dict] | None] = mapped_column(JSON)
    """Technologies the description names, extracted by
    ``pica_jobparse.enrich.extract_technologies`` and verified against the text:
    ``[{"name": "React", "key": "react"}, ...]``. ``key`` is
    ``pica_jobparse.text.technologies.technology_key(name)``, unique within the list, and is what
    ``match_technologies`` compares with ``WorkHistoryEntry.tech``. ``[]`` when none are
    named, ``None`` when the extraction did not run or failed."""
    salary: Mapped[dict | None] = mapped_column(JSON)
    """Salary stated by the job page (the scraper source's ``parse_salary`` hook) or else
    ``pica_jobparse.text.salary.salary_from_text(description)``:
    ``{"min": 15000.0, "max": 20000.0, "currency": "PLN", "period": "month", "gross": True,
    "raw": "..."}`` (any value may be ``None``). ``None`` when no salary was found."""
    work_mode: Mapped[str | None] = mapped_column(String(16))
    """``"remote"``, ``"hybrid"`` or ``"office"`` (``pica_jobparse.text.work_mode.WORK_MODES``),
    from the scraper source's ``parse_work_mode`` hook or else
    ``pica_jobparse.text.work_mode.work_mode_from_text(description)``. ``None`` when the page
    does not say."""
    parsed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    job: Mapped[Job] = relationship()
    company: Mapped[Company | None] = relationship(
        # Only company_id is written through the relationship: tenant_id stays the row's own.
        primaryjoin="and_(JobParseResult.tenant_id == Company.tenant_id, foreign(JobParseResult.company_id) == Company.id)",
    )


class Company(TenantMixin, Base):
    """A hiring company (or a past employer from the work history). ``id`` is
    ``pica_jobparse.text.company.company_key`` of its name, the same id every scraper
    assigns, so jobs from any job feed and local names (manual jobs, the career, e-mails)
    meet on the same row without any mapping. ``notes`` and ``tag`` are the user's."""

    __tablename__ = "companies"

    TAGS = ("favourite", "interested", "ghosted", "avoid")
    """Allowed values of ``tag``, in the order the UI cycles through them."""

    tenant_id: Mapped[str] = mapped_column(String(64), default=lambda: current_tenant.get(), primary_key=True)
    id: Mapped[str] = mapped_column(String(256), primary_key=True)
    """``company_key(name)``, e.g. ``"cd-projekt-red"``."""
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    """Display name: the first spelling seen."""
    notes: Mapped[str] = mapped_column(Text, default="")
    """Free-text notes about the company, edited by hand (also from its applications)."""
    tag: Mapped[str | None] = mapped_column(String(32))
    """One of ``TAGS`` set by hand, or ``None``; shown next to the company's jobs too."""
    filtered_out: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", nullable=False)
    """Set by hand: the company's jobs are kept out of the jobs inbox ("To decide")."""
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    parse_results: Mapped[list[JobParseResult]] = relationship(
        primaryjoin="and_(Company.tenant_id == JobParseResult.tenant_id, Company.id == foreign(JobParseResult.company_id))",
        viewonly=True,
    )


class WorkHistoryEntry(TenantMixin, Base):
    """One event on the user's career timeline: a position (``KIND_JOB``), an education entry
    (``KIND_EDUCATION``) or a certificate (``KIND_CERTIFICATE``).

    The columns are shared by every kind: ``role`` is the title (role, degree or certificate
    name), ``employer`` the organisation (employer, institution or issuer) and ``context``
    the free-form details."""

    __tablename__ = "work_history"

    KIND_JOB = "job"
    KIND_EDUCATION = "education"
    KIND_CERTIFICATE = "certificate"
    KINDS = (KIND_JOB, KIND_EDUCATION, KIND_CERTIFICATE)

    TRANSITION_PROMOTION = "promotion"
    TRANSITION_ROLE_CHANGE = "role_change"
    TRANSITIONS = (TRANSITION_PROMOTION, TRANSITION_ROLE_CHANGE)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(16), default=KIND_JOB, server_default=KIND_JOB)
    date_start: Mapped[date] = mapped_column(Date, index=True)
    date_end: Mapped[date | None] = mapped_column(Date)
    """``None`` means the position or education is ongoing; for a certificate it means the
    certificate is a single point in time (no duration)."""
    employer: Mapped[str] = mapped_column(String(256))
    """Employer, institution or issuer; may be blank for education and certificates."""
    role: Mapped[str] = mapped_column(String(256))
    location: Mapped[str | None] = mapped_column(String(256))
    tech: Mapped[list[str]] = mapped_column(JSON, default=list)
    """Technologies used in the role, stored as a JSON array of strings."""
    context: Mapped[str | None] = mapped_column(Text)
    """Free-form, potentially long description of the role."""
    transition: Mapped[str | None] = mapped_column(String(16))
    """For a position only: ``TRANSITION_PROMOTION`` or ``TRANSITION_ROLE_CHANGE`` when the role
    continues the candidate's previous position at the same employer (see
    ``app.services.career``); ``None`` for a new employment."""
    exclude_from_cv: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    """Keep the entry off generated CVs (e.g. a private project or a recent course). It still
    counts as experience and knowledge wherever jobs are scored and matched (see
    ``app.services.candidate_profile.scoring_entries``)."""
    application_id: Mapped[int | None] = mapped_column(
        ForeignKey("applications.id", ondelete="SET NULL"), unique=True, index=True
    )
    """The application whose accepted offer created the entry (``None`` for entries added by
    hand, or once that application is deleted)."""
    prefill_state: Mapped[str | None] = mapped_column(String(16))
    """Progress of filling the entry in from its application with the LLM: ``PREFILL_QUEUED``,
    ``PREFILL_DONE`` or ``PREFILL_FAILED``; ``None`` for entries added by hand."""
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    PREFILL_QUEUED = "queued"
    PREFILL_DONE = "done"
    PREFILL_FAILED = "failed"

    journal_context: Mapped[str | None] = mapped_column(Text)
    """Role description built by the LLM from the work journal's monthly summaries (see
    ``app.services.work_journal``); used wherever ``context`` is blank."""
    journal_tech: Mapped[list[str] | None] = mapped_column(JSON)
    """Technologies named in the work journal's monthly summaries, most frequent first; used
    wherever ``tech`` is empty."""
    journal_hash: Mapped[str | None] = mapped_column(String(64))
    """Hash of the monthly summaries ``journal_context`` was built from (stale when it differs)."""
    journal_warnings: Mapped[list[str] | None] = mapped_column(JSON)
    """What the last journal refresh (an RQ job) could not regenerate; ``None`` when all went well."""
    journal_failed_hash: Mapped[str | None] = mapped_column(String(64))
    """Hash of the monthly summaries whose description failed the truthfulness check: it is not
    retried until the summaries change."""
    journal_failed_months: Mapped[dict[str, str] | None] = mapped_column(JSON)
    """Month (ISO date of its first day) -> hash of that month's notes whose summary failed the
    truthfulness check: the month is not retried until its notes change."""
    journal_suggestions: Mapped[list[str] | None] = mapped_column(JSON)
    """Short phrases drafted by the LLM from the latest journal notes, offered as one-tap pills by
    the dashboard's quick log (see ``app.services.work_journal.refresh_suggestions``)."""
    journal_suggestions_hash: Mapped[str | None] = mapped_column(String(64))
    """Hash of the notes ``journal_suggestions`` were drafted from (stale when it differs)."""

    application: Mapped[Application | None] = relationship(back_populates="work_entry")
    journal_entries: Mapped[list[WorkJournalEntry]] = relationship(
        back_populates="role",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="(WorkJournalEntry.logged_on.desc(), WorkJournalEntry.id.desc())",
    )
    journal_months: Mapped[list[WorkJournalMonth]] = relationship(
        back_populates="role",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="WorkJournalMonth.month.desc()",
    )

    @property
    def pending(self) -> bool:
        """The position has not started yet (it starts in the future). Pending positions are
        left out of CVs and the candidate profile until their start date."""
        return self.date_start > date.today()

    @property
    def effective_context(self) -> str | None:
        """What the user wrote in ``context``; when blank, the description built from the
        work journal. A user edit always wins and is never overwritten by the journal."""
        if (self.context or "").strip():
            return self.context
        return self.journal_context

    @property
    def effective_tech(self) -> list[str]:
        """``tech`` as the user set it; when empty, the technologies from the work journal."""
        return list(self.tech or []) or list(self.journal_tech or [])


class WorkJournalEntry(TenantMixin, Base):
    """One raw note in the work journal of a position: what the user did, in their own words.
    Notes are never rewritten by the app; the polished ``WorkJournalMonth`` summaries are
    built from them."""

    __tablename__ = "work_journal_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    work_history_id: Mapped[int] = mapped_column(ForeignKey("work_history.id", ondelete="CASCADE"), index=True)
    logged_on: Mapped[date] = mapped_column(Date, index=True, default=date.today)
    """The day the work happened (defaults to the day it was logged; may be backfilled)."""
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    """When the note was logged; the "last entry" of a position is the latest of these."""
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    role: Mapped[WorkHistoryEntry] = relationship(back_populates="journal_entries")


class WorkJournalMonth(TenantMixin, Base):
    """The LLM-polished summary of one month of a position's work journal. Regenerated lazily
    (on request) when ``source_hash`` no longer matches the month's notes."""

    __tablename__ = "work_journal_months"
    __table_args__ = (UniqueConstraint("work_history_id", "month"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    work_history_id: Mapped[int] = mapped_column(ForeignKey("work_history.id", ondelete="CASCADE"), index=True)
    month: Mapped[date] = mapped_column(Date)
    """First day of the month summarised."""
    summary: Mapped[str] = mapped_column(Text, default="")
    accomplishments: Mapped[list[str]] = mapped_column(JSON, default=list)
    tech: Mapped[list[str]] = mapped_column(JSON, default=list)
    source_hash: Mapped[str] = mapped_column(String(64))
    """Hash of the notes the summary was built from (see ``app.services.work_journal``)."""
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    role: Mapped[WorkHistoryEntry] = relationship(back_populates="journal_months")


class CandidateProfile(TenantMixin, Base):
    """Free-text description of the candidate. Several rows may exist; only the most
    recently created one (highest ``id``) is considered current."""

    __tablename__ = "candidate_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    content: Mapped[str] = mapped_column(Text, default="")
    work_history_id: Mapped[str | None] = mapped_column(String(256))
    """Opaque reference to the work history this profile was built from (free string for now)."""
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class OpenRouterUsage(TenantMixin, Base):
    """OpenRouter spend summed per UTC hour and per (``source``, ``kind``, ``model``,
    ``status``). Each call made through ``app.services.openrouter`` adds itself to its row
    with one upsert (``record_usage``), so the table grows by at most one row per hour and
    combination; no prompt or response is stored. Replaces the per-call ``openrouter_calls``
    log, which the baseline migration drops."""

    __tablename__ = "openrouter_usage"
    __table_args__ = (
        UniqueConstraint("tenant_id", "hour", "source", "kind", "model", "status", name="uq_openrouter_usage_bucket"),
    )

    KIND_CHAT = "chat"
    KIND_DECISION = "decision"
    STATUS_OK = "ok"
    STATUS_FAILED = "failed"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    hour: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    """Start of the UTC hour the calls were made in."""
    source: Mapped[str] = mapped_column(String(128))
    """Who made the calls, e.g. ``api.openrouter.chat`` or ``tasks.parse``."""
    kind: Mapped[str] = mapped_column(String(16))
    """``chat`` (free text) or ``decision`` (structured JSON)."""
    model: Mapped[str] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(16))
    """``ok`` or ``failed``."""
    calls: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    cost: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    """USD, summed from ``usage.cost`` as reported by the API."""
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class JobEvaluation(TenantMixin, Base):
    """How well a parsed job (``job_parse_results``) matches a ``CandidateProfile``, as
    judged by the OpenRouter decisions API (``app.tasks.evaluate``). One row per
    (parsed job, profile) pair; a newer profile yields a fresh row for every job."""

    __tablename__ = "job_evaluations"
    __table_args__ = (UniqueConstraint("job_parse_result_id", "candidate_profile_id", name="uq_job_evaluation_pair"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_parse_result_id: Mapped[int] = mapped_column(
        ForeignKey("job_parse_results.id", ondelete="CASCADE"), index=True, nullable=False
    )
    candidate_profile_id: Mapped[int] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True, nullable=False
    )
    match_probability: Mapped[float] = mapped_column(Float, nullable=False)
    """Probability (0-1) that the job is a good match, from the ``noul`` answer. Scored also when
    the posting does not accept candidates from the candidate's country (see
    ``location_probability``); older such rows hold a placeholder ``0``."""
    location_probability: Mapped[float | None] = mapped_column(Float)
    """Probability (0-1) that the posting accepts candidates living in
    ``CandidateDetails.country``; ``None`` when no country was set (or for scores made
    before the check existed). Below ``settings.location_match_threshold`` the job is kept out
    of the inbox whatever its score."""
    growth_reach: Mapped[int | None] = mapped_column(Integer)
    """``CandidateDetails.growth_reach`` the job was scored with (0 = current skills only,
    4 = transferable skills and reskilling count); ``None`` for scores made before the
    setting existed."""
    work_mode_excluded: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", nullable=False)
    """The job's work mode is not in ``CandidateDetails.work_modes``, so it was scored 0 without
    an OpenRouter call."""
    settings_key: Mapped[str | None] = mapped_column(String(160))
    """``CandidatePreferences.key`` (growth reach and country) the score was made with by the
    LLM; ``None`` for work-mode exclusions and for scores made before the key was kept."""
    score_cache: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}", nullable=False)
    """Scores of this pair under other settings, ``{settings_key: {"match_probability",
    "location_probability", "model", "explanation"}}``, restored by
    ``app.tasks.evaluate.rescore_recent_jobs`` when the settings switch back."""
    model: Mapped[str | None] = mapped_column(String(128))
    """OpenRouter model that produced the score (``None`` for scores made before it was kept)."""
    explanation: Mapped[str | None] = mapped_column(Text)
    """Short LLM-written reason for the score (matching and missing experience), generated on
    request (``POST /api/jobs/{job_id}/explanation``) and kept with this (job, profile) pair."""
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    job_parse_result: Mapped[JobParseResult] = relationship()
    candidate_profile: Mapped[CandidateProfile] = relationship()


class JobDecision(TenantMixin, Base):
    """What the user decided about a parsed job on the Jobs tab: ``accepted`` (an
    application was created for it) or ``rejected`` (dismissed, shown crossed out). One row
    per parsed job, so the decision survives re-evaluation against a newer profile. Relevant
    jobs without a decision (and without an application) form the Jobs tab inbox."""

    __tablename__ = "job_decisions"

    ACCEPTED = "accepted"
    REJECTED = "rejected"
    DECISIONS = (ACCEPTED, REJECTED)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_parse_result_id: Mapped[int] = mapped_column(
        ForeignKey("job_parse_results.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class JobEvaluationFailure(TenantMixin, Base):
    """Bookkeeping for a (parsed job, profile) pair whose OpenRouter call failed, so the
    evaluation is retried with a backoff instead of on every run. One row per pair; it is
    deleted once the pair is scored successfully (see ``app.tasks.evaluate``)."""

    __tablename__ = "job_evaluation_failures"
    __table_args__ = (
        UniqueConstraint("job_parse_result_id", "candidate_profile_id", name="uq_job_evaluation_failure_pair"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_parse_result_id: Mapped[int] = mapped_column(
        ForeignKey("job_parse_results.id", ondelete="CASCADE"), index=True, nullable=False
    )
    candidate_profile_id: Mapped[int] = mapped_column(
        ForeignKey("candidate_profiles.id", ondelete="CASCADE"), index=True, nullable=False
    )
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    """How many times the pair has failed so far."""
    last_error: Mapped[str | None] = mapped_column(Text)
    last_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    """The pair is not selected for evaluation before this time."""


class CandidateDetails(TenantMixin, Base):
    """Personal details printed on a generated CV (name, contact lines, languages and
    photo); the consent clause is in ``CVSettings``. At most one row per tenant exists
    and ``PUT /api/candidate-details`` upserts it. Education and certifications are career events in ``WorkHistoryEntry``."""

    __tablename__ = "candidate_details"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    first_name: Mapped[str] = mapped_column(String(128), default="")
    last_name: Mapped[str] = mapped_column(String(128), default="")
    email: Mapped[str] = mapped_column(String(256), default="")
    phone: Mapped[str] = mapped_column(String(64), default="")
    website: Mapped[str] = mapped_column(String(512), default="")
    github: Mapped[str] = mapped_column(String(512), default="")
    linkedin: Mapped[str] = mapped_column(String(512), default="")
    location: Mapped[str] = mapped_column(String(256), default="")
    country: Mapped[str] = mapped_column(String(128), default="")
    """Country the candidate lives in; not printed on the CV. Job scoring
    (``app.tasks.evaluate``) drops postings that only accept candidates from elsewhere.
    Blank = no location check."""
    growth_reach: Mapped[int] = mapped_column(Integer, default=2, server_default="2", nullable=False)
    """Career-growth slider for job scoring (``app.tasks.evaluate``), 0-4: 0 = roles matching
    the current skillset exactly, 4 = roles where experience transfers or is quickly gained.
    Applies to jobs scored after it changes."""
    work_modes: Mapped[list[str]] = mapped_column(
        JSON, default=lambda: ["remote", "hybrid", "office"], server_default='["remote", "hybrid", "office"]', nullable=False
    )
    """Work modes the candidate accepts (``remote``, ``hybrid``, ``office``); job scoring gives
    0 to jobs with another known work mode. Jobs without a work mode are always kept."""
    photo: Mapped[str] = mapped_column(Text, default="")
    """Profile picture as a ``data:image/...;base64,`` URL (scaled down in the browser); blank = none."""
    languages: Mapped[list[dict]] = mapped_column(JSON, default=list)
    """``[{"language": "English", "level": "Advanced (C1)"}, ...]``."""
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class CVSettings(TenantMixin, Base):
    """CV settings edited in Settings > CV Settings: the consent clause, the CV theme, whether
    the profile picture is printed and overrides of the timeline rules (``app.tasks.cv.history``).
    One row per tenant, created on first use by ``app.services.cv_settings.get_cv_settings``. A
    ``None`` rule uses the ``cv_*`` default from ``app.config.Settings``."""

    __tablename__ = "cv_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), default=lambda: current_tenant.get(), unique=True, index=True)
    consent_text: Mapped[str] = mapped_column(Text, default="")
    """Data-processing consent printed in small type at the end of the CV; blank = omitted."""
    max_entries: Mapped[int | None] = mapped_column(Integer)
    min_entries: Mapped[int | None] = mapped_column(Integer)
    high_relevance: Mapped[float | None] = mapped_column(Float)
    irrelevant_relevance: Mapped[float | None] = mapped_column(Float)
    min_months: Mapped[int | None] = mapped_column(Integer)
    trim_overlaps: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1", nullable=False)
    """Trim or drop overlapping roles so the CV never shows parallel employment; off: every
    role keeps its own dates and overlaps are listed as they are."""
    theme: Mapped[str | None] = mapped_column(String(32))
    """Key of the theme every CV is typeset in (``app.tasks.cv.themes``) unless an application's
    CV edits pick another; ``None``: the default theme."""
    photo: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", nullable=False)
    """Whether CVs print the profile picture (``CandidateDetails.photo``) in their header, unless
    an application's CV edits say otherwise (``Application.cv_overrides["photo"]``)."""
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class JobCategorySettings(TenantMixin, Base):
    """Which role categories of the job feed the candidate opted in to, and the cached fit
    scores shown next to each (``app.services.job_categories``). One row per tenant,
    created on first use. Only postings of the selected categories are ingested
    (``app.tasks.ingest``): nothing is pulled before the candidate chooses."""

    __tablename__ = "job_category_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), default=lambda: current_tenant.get(), unique=True, index=True)
    selected: Mapped[list[str] | None] = mapped_column(JSON)
    """Category keys (``pica_jobparse.text.role_category``); ``None`` = never chosen
    (the Jobs page asks), ``[]`` = skipped. Either way no postings are ingested."""
    scores: Mapped[dict[str, float] | None] = mapped_column(JSON)
    """Probability per category key that it fits the candidate (Jev, ``llm_calls.JOB_CATEGORY_FIT``)."""
    scores_key: Mapped[str | None] = mapped_column(String(64))
    """``work_history_id`` of the history ``scores`` were computed from; another id = stale."""
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class GeneratedCV(TenantMixin, Base):
    """A CV tailored to one parsed job by ``app.tasks.cv.generate_cv``. The row is created
    (``queued``) when the generation is requested and updated by the task as it runs; the
    ``.tex`` and ``.pdf`` land under ``settings.cv_root / <id>``."""

    __tablename__ = "generated_cvs"

    STATUS_QUEUED = "queued"
    STATUS_RUNNING = "running"
    STATUS_FINISHED = "finished"
    STATUS_FAILED = "failed"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_parse_result_id: Mapped[int] = mapped_column(
        ForeignKey("job_parse_results.id", ondelete="CASCADE"), index=True, nullable=False
    )
    rq_job_id: Mapped[str | None] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(16), default=STATUS_QUEUED, index=True)
    """``queued`` -> ``running`` -> ``finished`` or ``failed``."""
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    headline_role: Mapped[str | None] = mapped_column(String(256))
    """Job title printed under the candidate's name."""
    core_technologies: Mapped[list[str]] = mapped_column(JSON, default=list)
    """The one or two technologies printed next to the headline role."""
    summary: Mapped[str | None] = mapped_column(Text)
    """Professional summary that opens the CV."""
    tex_path: Mapped[str | None] = mapped_column(String(1024))
    pdf_path: Mapped[str | None] = mapped_column(String(1024))
    pipeline: Mapped[dict | None] = mapped_column(JSON)
    """What the pipeline did: relevance per role, which roles were listed or condensed,
    the timeline log and any warnings (steps that fell back to the original text)."""
    overrides: Mapped[dict | None] = mapped_column(JSON)
    """The user's edits applied to the base CV (``Application.cv_overrides`` when it was
    queued, ``tailored`` included); ``None`` for a CV the pipeline generated."""
    base_cv_id: Mapped[int | None] = mapped_column(ForeignKey("generated_cvs.id"))
    """The CV the user's ``overrides`` were applied to (``app.tasks.cv.generate.apply_overrides``):
    its text, placements and categories are reused as they are, without any LLM call, and
    ``pipeline`` stays ``None``. ``None``: generated by the full pipeline."""
    theme: Mapped[str | None] = mapped_column(String(32))
    """Key of the theme the CV is typeset in (``app.tasks.cv.themes``), settled when it is queued:
    the application's CV edits' theme, else the one in CV settings. ``None``: the default theme
    (CVs from before themes)."""
    photo: Mapped[bool | None] = mapped_column(Boolean)
    """Whether the CV prints the profile picture, settled when it is queued like ``theme``.
    ``None``: no picture (CVs from before the setting)."""

    job_parse_result: Mapped[JobParseResult] = relationship()
    base: Mapped[GeneratedCV | None] = relationship(remote_side=[id])


class ApplicationStatus(TenantMixin, Base):
    """A state an ``Application`` can be in (``APPLIED``, ``INTERVIEW``, ...). Kept in a
    table rather than an enum so new states can be added without a schema change; the
    defaults in ``DEFAULTS`` are created by ``app.services.applications.ensure_statuses``."""

    __tablename__ = "application_statuses"
    __table_args__ = (Index("uq_application_statuses_tenant_key", "tenant_id", "key", unique=True),)

    DEFAULTS: tuple[tuple[str, str, str], ...] = (
        ("SHORTLISTED", "Shortlisted", "APPLIED"),
        ("APPLIED", "Applied", "INTERVIEW"),
        ("INTERVIEW", "Interview", "INTERVIEW"),
        ("OFFER", "Offer", ""),
        ("REJECTED", "Rejected", ""),
        ("CLOSED", "Closed", ""),
        ("ACCEPTED", "Accepted", ""),
        ("DECLINED", "Declined", ""),
    )
    """``(key, label, next_key)`` triples created on first use, in display order; an empty
    ``next_key`` means the state has no default successor."""

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    key: Mapped[str] = mapped_column(String(64))
    """Stable identifier used by the API, upper case (``APPLIED``)."""
    label: Mapped[str] = mapped_column(String(128))
    position: Mapped[int] = mapped_column(Integer, default=0)
    """Display order; lower first."""
    next_key: Mapped[str | None] = mapped_column(String(64))
    """``key`` of the state an application usually moves to from this one (one click in
    the UI); ``None`` when there is no default next state."""
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Application(TenantMixin, Base):
    """A job application made for an evaluated job. One per parsed job (re-evaluating the
    job against a newer profile does not allow a second one). Its current state is the most
    recent ``ApplicationEvent``; ``notes`` is free text about the application as a whole."""

    __tablename__ = "applications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_parse_result_id: Mapped[int] = mapped_column(
        ForeignKey("job_parse_results.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    job_evaluation_id: Mapped[int | None] = mapped_column(ForeignKey("job_evaluations.id", ondelete="SET NULL"), index=True)
    """The evaluation the application was created from (``None`` once it is deleted)."""
    generated_cv_id: Mapped[int | None] = mapped_column(ForeignKey("generated_cvs.id", ondelete="SET NULL"), index=True)
    """The CV generated for this application (the latest one when regenerated)."""
    notes: Mapped[str] = mapped_column(Text, default="")
    start_date: Mapped[date | None] = mapped_column(Date)
    """Agreed start date of the offered position, if known; accepting the offer uses it as
    the start of the work-history entry it creates."""
    salary_override: Mapped[dict | None] = mapped_column(JSON)
    """Salary entered by the user, replacing the parsed ``JobParseResult.salary`` (same shape,
    without ``raw``). Kept on the application so re-parsing the job never overwrites it;
    ``None``: use the parsed one."""
    work_mode_override: Mapped[str | None] = mapped_column(String(16))
    """Work mode entered by the user (one of ``WORK_MODES``), replacing the parsed
    ``JobParseResult.work_mode``; ``None``: use the parsed one."""
    cv_overrides: Mapped[dict | None] = mapped_column(JSON)
    """The user's edits to how this application's CV is generated:
    ``{"headline_role"?: str, "summary"?: str, "roles"?: {"<work_history id>": "main" | "early" | "drop"},
    "contexts"?: {"<work_history id>": str}, "techs"?: {"<work_history id>": [str]}, "theme"?: str, "photo"?: bool}``
    (applied by ``app.tasks.cv.generate``); ``None``: no edits."""
    career_growth: Mapped[dict | None] = mapped_column(JSON)
    """The LLM's career-growth assessment of the offered role against the work history, made by
    ``app.tasks.career_growth`` when the application reaches ``OFFER``:
    ``{"status": "queued" | "done" | "failed", "rq_job_id": str, "work_history_id": str,
    "score": 1-10, "verdict": str, "recommendation": str, "error": str, "generated_at": iso}``
    (the result fields are set once ``done``); ``None``: never assessed."""
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    job_parse_result: Mapped[JobParseResult] = relationship()
    job_evaluation: Mapped[JobEvaluation | None] = relationship()
    generated_cv: Mapped[GeneratedCV | None] = relationship()
    work_entry: Mapped[WorkHistoryEntry | None] = relationship(back_populates="application", passive_deletes=True)
    """The work-history entry created when the offer was accepted."""
    events: Mapped[list[ApplicationEvent]] = relationship(
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="(ApplicationEvent.occurred_at, ApplicationEvent.id)",
    )

    @property
    def history(self) -> list[ApplicationEvent]:
        """States the application actually went through, oldest first (planned rounds left out)."""
        held = [e for e in self.events if not e.planned]
        return sorted(held, key=_history_key)

    @property
    def plan(self) -> list[ApplicationEvent]:
        """Planned interview rounds not held yet, in round order."""
        return sorted((e for e in self.events if e.planned), key=lambda e: e.id)

    @property
    def current_event(self) -> ApplicationEvent | None:
        """The latest state change (planned rounds do not count)."""
        history = self.history
        return history[-1] if history else None


# Shortlisting and applying always come first, whatever their dates: interview rounds may be
# dated any time (even before applying), and must not make ``APPLIED`` the current state.
HISTORY_STAGE_RANK = {"SHORTLISTED": 0, "APPLIED": 1}


def _history_key(event: ApplicationEvent) -> tuple:
    """Shortlisted, then applied, then the rest oldest first, then by id, even for events whose
    order changed in memory (a held planned round keeps its old position in
    ``Application.events`` until reloaded)."""
    occurred = event.occurred_at
    if occurred is not None and occurred.tzinfo is not None:
        occurred = occurred.replace(tzinfo=None)
    return (
        HISTORY_STAGE_RANK.get(event.status.key, len(HISTORY_STAGE_RANK)),
        occurred is None,
        occurred or datetime.min,
        event.id or 0,
    )


class ApplicationEvent(TenantMixin, Base):
    """One state the application went through (applied on X, interview on Y, ...), with a
    note of its own, or, with ``planned``, an interview round that is expected but not held
    yet (always ``INTERVIEW``). Recording an interview fills the first planned round."""

    __tablename__ = "application_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    application_id: Mapped[int] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE"), index=True, nullable=False
    )
    status_id: Mapped[int] = mapped_column(
        ForeignKey("application_statuses.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    note: Mapped[str] = mapped_column(Text, default="")
    planned: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    """A planned interview round that has not happened yet."""
    stage_entry: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    """The ``INTERVIEW`` state that moved the application into the interview stage: part of
    the history (and the current state until a round is held) but not a round itself."""
    title: Mapped[str] = mapped_column(String(128), default="")
    """Kind of interview round ("Culture match", "Technical", ...)."""
    duration_minutes: Mapped[int | None] = mapped_column(Integer)
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=_default_occurred_at)
    """When the state was reached (defaults to when it was recorded; editable). For a planned
    round the optional scheduled time; always set on held events."""
    source: Mapped[str] = mapped_column(String(16), default="manual", server_default="manual")
    """Who recorded the state: ``SOURCE_MANUAL`` (the user) or ``SOURCE_GMAIL`` (the Gmail
    rejection monitor, shown with a lightning bolt in the UI)."""
    source_ref: Mapped[str | None] = mapped_column(String(128))
    """Reference to what triggered an automatic event (the Gmail message id)."""
    prep_sheet: Mapped[dict | None] = mapped_column(JSON)
    """The LLM-made prep sheet of a planned interview round (``app.tasks.interview_prep``):
    ``{"status": "queued" | "done" | "failed", "rq_job_id": str, "round_type": str,
    "text": str, "edited": bool, "error": str, "generated_at": iso}``. ``text`` is Markdown
    the user may edit (``edited``); its journal citations link to
    ``#/employment/<work_history id>/<journal entry id>``. ``None``: never made."""
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    SOURCE_MANUAL = "manual"
    SOURCE_GMAIL = "gmail"

    application: Mapped[Application] = relationship(back_populates="events")
    status: Mapped[ApplicationStatus] = relationship()


class GmailMonitorSettings(TenantMixin, Base):
    """Configuration and run state of the Gmail rejection monitor. One row per tenant,
    created on first use by ``app.services.gmail_monitor.get_monitor_settings``.

    The monitored mailbox is reached through a Google Apps Script web app the user deploys
    in that account (``script_url``); every request carries ``secret``. The account is the
    e-mail in the personal details (``CandidateDetails.email``, see
    ``app.services.gmail_monitor.monitored_email``); the script must report the same one."""

    __tablename__ = "gmail_monitor_settings"

    DEFAULT_LABEL = "rejection-registered"
    DEFAULT_INTERVIEW_LABEL = "interview-steps-registered"
    DEFAULT_INTERVAL_SECONDS = 30 * 60
    DEFAULT_LOOKBACK_DAYS = 7
    DEFAULT_THRESHOLD = 0.9

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), default=lambda: current_tenant.get(), unique=True, index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    script_url: Mapped[str] = mapped_column(String(1024), default="")
    """``https://script.google.com/macros/s/.../exec`` of the deployed web app."""
    secret: Mapped[str] = mapped_column(String(128), nullable=False)
    """Shared token embedded in the script and sent with every request."""
    label: Mapped[str] = mapped_column(String(128), default=DEFAULT_LABEL)
    """Gmail label added to the mails whose rejection was registered."""
    interview_label: Mapped[str] = mapped_column(String(128), default=DEFAULT_INTERVIEW_LABEL)
    """Gmail label added to the mails whose interview steps were stored (read state kept)."""
    interval_seconds: Mapped[int] = mapped_column(Integer, default=DEFAULT_INTERVAL_SECONDS)
    lookback_days: Mapped[int] = mapped_column(Integer, default=DEFAULT_LOOKBACK_DAYS)
    """Only unread mails received within this many days are checked."""
    threshold: Mapped[float] = mapped_column(Float, default=DEFAULT_THRESHOLD)
    """Minimum probability (0-1) that a mail is a rejection before it is acted on."""
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    """When the scheduler runs the check next; ``None`` means as soon as possible."""
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_status: Mapped[str | None] = mapped_column(String(16))
    """``ok`` or ``failed``."""
    last_error: Mapped[str | None] = mapped_column(Text)
    last_summary: Mapped[dict | None] = mapped_column(JSON)
    """Counts of the last run: ``{"checked": n, "applied": n, ...}``."""
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class GmailProcessedMail(TenantMixin, Base):
    """A mail the Gmail rejection monitor looked at, whatever the outcome, so it is never
    sent to OpenRouter twice. Only ``OUTCOME_APPLIED`` mails are marked read and labelled;
    the others are left untouched in the inbox."""

    __tablename__ = "gmail_processed_mails"
    __table_args__ = (Index("uq_gmail_processed_mails_tenant_message", "tenant_id", "message_id", unique=True),)

    OUTCOME_APPLIED = "applied"
    """Rejection registered on ``application_id``; the mail was marked read and labelled."""
    OUTCOME_NOT_REJECTION = "not_rejection"
    """Not a rejection with enough confidence."""
    OUTCOME_EXTRACTION_FAILED = "extraction_failed"
    """Company could not be read from the mail."""
    OUTCOME_NO_MATCH = "no_match"
    """No open application matches the company (and role)."""
    OUTCOME_AMBIGUOUS = "ambiguous"
    """Several open applications match and the role does not single one out."""
    OUTCOME_MARK_FAILED = "mark_failed"
    """Rejection registered, but the mail could not be marked read / labelled."""
    OUTCOME_ERROR = "error"
    """Processing failed unexpectedly (see ``error``)."""

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    message_id: Mapped[str] = mapped_column(String(128))
    thread_id: Mapped[str | None] = mapped_column(String(128))
    subject: Mapped[str] = mapped_column(String(1024), default="")
    sender: Mapped[str] = mapped_column(String(512), default="")
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[str] = mapped_column(String(32), index=True)
    probability: Mapped[float | None] = mapped_column(Float)
    """Probability that the mail is a rejection (Jev ``is_rejection``)."""
    company: Mapped[str | None] = mapped_column(String(512))
    role: Mapped[str | None] = mapped_column(String(512))
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id", ondelete="SET NULL"), index=True)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class GmailInterviewMail(TenantMixin, Base):
    """A mail the Gmail interview-steps check looked at (see
    ``app.tasks.gmail.interview_steps``), so it is never sent to OpenRouter twice. Only
    ``OUTCOME_APPLIED`` mails are labelled; their read state is never changed."""

    __tablename__ = "gmail_interview_mails"
    __table_args__ = (Index("uq_gmail_interview_mails_tenant_message", "tenant_id", "message_id", unique=True),)

    OUTCOME_APPLIED = "applied"
    """Interview steps stored on the job of ``application_id`` (and planned on the application
    when it had no planned rounds); the mail was labelled."""
    OUTCOME_NO_STEPS = "no_steps"
    """The mail does not describe the interview process (or the steps failed the checks)."""
    OUTCOME_EXTRACTION_FAILED = "extraction_failed"
    """Company could not be read from the mail."""
    OUTCOME_NO_MATCH = "no_match"
    """No open application matches the company (and role)."""
    OUTCOME_AMBIGUOUS = "ambiguous"
    """Several open applications match and the role does not single one out."""
    OUTCOME_HAS_STEPS = "has_steps"
    """The matched job already has interview steps; they are not overwritten."""
    OUTCOME_LABEL_FAILED = "label_failed"
    """Steps stored, but the mail could not be labelled (retried by the next run)."""
    OUTCOME_ERROR = "error"
    """Processing failed unexpectedly (see ``error``)."""

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    message_id: Mapped[str] = mapped_column(String(128))
    thread_id: Mapped[str | None] = mapped_column(String(128))
    subject: Mapped[str] = mapped_column(String(1024), default="")
    sender: Mapped[str] = mapped_column(String(512), default="")
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[str] = mapped_column(String(32), index=True)
    present_probability: Mapped[float | None] = mapped_column(Float)
    """Jev: probability that the mail describes the interview process."""
    faithful_probability: Mapped[float | None] = mapped_column(Float)
    """Jev: probability that the extracted steps are stated in the mail."""
    steps: Mapped[list[dict] | None] = mapped_column(JSON)
    """The extracted steps (``JobParseResult.interview_steps`` format)."""
    company: Mapped[str | None] = mapped_column(String(512))
    role: Mapped[str | None] = mapped_column(String(512))
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id", ondelete="SET NULL"), index=True)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SupportPrompt(TenantMixin, Base):
    """The voluntary "Buy me a coffee" prompt. One row per tenant, created by the first
    accepted offer (``app.api.routes.support``): the popup shows once then, and the menu offers
    it from that moment on."""

    __tablename__ = "support_prompt"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(64), default=lambda: current_tenant.get(), unique=True, index=True)
    first_shown_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
