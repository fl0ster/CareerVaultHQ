"""The ``/v1`` HTTP API: the feed (postings), the source list, run now,
extract-from-URL and enrichment. Auth: ``Authorization: Bearer $SCRAPER_TOKEN`` when the
token is set (always set it for a managed service); open otherwise (bundled mode).

The config page (``/``) and ``/v1/admin`` are for the operator: see ``admin_auth`` for who
gets in. On AWS Lambda (``SCRAPER_LAMBDA_ROLE``) the ``api`` function serves all of this and
the ``tick`` function takes ``POST /_lambda/event``: a scrape pass, or an admin password reset.
"""

from __future__ import annotations

import asyncio
import logging
import secrets
import time
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timedelta
from pathlib import Path
from typing import Annotated, Any

from careervault_jobparse.text.company import COMPANY_KEY_VERSION
from fastapi import Body, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from careervault_scraper import __version__, admin_auth, enrich, extract, overrides, safe_fetch
from careervault_scraper.catalog import sync_sources
from careervault_scraper.companies import company_for
from careervault_scraper.config import Settings, get_settings
from careervault_scraper.db import init_db, session_factory
from careervault_scraper.feed import postings_page, pruned_through
from careervault_scraper.llm import LlmError, LlmNotConfigured, OpenRouterClient
from careervault_scraper.scheduler import Scheduler
from careervault_scraper.store import Company, Posting, Run, Source, aware

log = logging.getLogger(__name__)

ADMIN_PAGE = Path(__file__).with_name("static") / "admin.html"

# --- contract models ----------------------------------------------------------------------


class Capabilities(BaseModel):
    run_now: bool
    extract: bool = True
    enrich: bool


class Meta(BaseModel):
    version: str
    retention_days: int
    company_key_version: int
    """Version of the company id function; clients sharing it agree on company ids."""
    capabilities: Capabilities


class SourceOut(BaseModel):
    key: str
    name: str
    url: str | None
    health: str
    module_error: str | None
    last_run_at: datetime | None
    last_success_at: datetime | None
    last_error: str | None
    last_scraped_count: int | None
    last_new_count: int | None
    next_scrape_at: datetime | None
    """When the scheduler runs the source next (``None`` while disabled)."""
    interval_seconds: int
    """Effective time between scrapes (the source's own, else the default)."""
    enabled: bool = True
    """Scheduled scrapes on (config page); a disabled source's postings stay in the feed."""
    interval_override_seconds: int | None = None
    """The source's own interval (``None``: ``SCRAPER_INTERVAL_SECONDS`` applies)."""


class CompanyRef(BaseModel):
    id: str
    """``careervault_jobparse.text.company.company_key`` of the name: the same in every
    scraper and in the app (see ``Meta.company_key_version``)."""
    name: str


class Enrichment(BaseModel):
    technologies: list[dict[str, str]]
    """``[{"name": "React", "key": "react"}, ...]``, deduplicated by key."""
    interview_steps: list[dict[str, Any]]
    """``[{"number": 1, "title": "HR call", "duration_minutes": 30}, ...]``."""


class PostingOut(BaseModel):
    id: int
    """Feed cursor: pass the last one seen as ``after``."""
    source: str
    link: str
    title: str | None
    company: CompanyRef | None
    company_raw: str | None
    description: str | None
    salary: dict[str, Any] | None
    work_mode: str | None
    first_seen_at: datetime
    last_seen_at: datetime
    enrichment: Enrichment | None
    html: str | None = None
    """Only with ``include_html=1``."""


class PostingPageOut(BaseModel):
    items: list[PostingOut]
    next_cursor: int
    truncated: bool
    """The cursor is older than postings already pruned (client away past retention)."""


class ExtractIn(BaseModel):
    url: str = Field(min_length=1, max_length=2048)


class ExtractOut(BaseModel):
    title: str
    company: CompanyRef | None
    company_raw: str
    description: str
    salary: dict[str, Any] | None
    work_mode: str | None
    source: str | None


# --- dependencies -------------------------------------------------------------------------


def get_session() -> Iterator[Session]:
    with session_factory()() as session:
        yield session


def _check_bearer(expected: str, authorization: str | None) -> None:
    if not expected:
        return
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not secrets.compare_digest(token.encode(), expected.encode()):
        raise HTTPException(401, "invalid or missing bearer token", headers={"WWW-Authenticate": "Bearer"})


def require_token(
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    """Feed clients: ``SCRAPER_TOKEN`` (open when unset)."""
    _check_bearer(settings.token, authorization)


def require_admin(
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    """The config page and ``/v1/admin``: a signed-in admin (``admin_auth``), else the bearer
    ``SCRAPER_ADMIN_TOKEN``; while no admin account exists (and off Lambda), the older rule:
    ``SCRAPER_ADMIN_TOKEN``, else ``SCRAPER_TOKEN``, open when both are unset."""
    if admin_auth.signed_in(session, request) is not None:
        admin_auth.check_origin(request)
        return
    scheme, _, token = (authorization or "").partition(" ")
    if settings.admin_token and scheme.lower() == "bearer":
        if secrets.compare_digest(token.encode(), settings.admin_token.encode()):
            return
    if not settings.lambda_role and not admin_auth.has_accounts(session):
        _check_bearer(settings.admin_token or settings.token, authorization)
        return
    raise HTTPException(401, "sign in on the config page", headers={"WWW-Authenticate": "Bearer"})


def get_effective_settings(
    session: Annotated[Session, Depends(get_session)], settings: Annotated[Settings, Depends(get_settings)]
) -> Settings:
    """The environment's settings with the config page's overrides."""
    return overrides.effective_settings(session, settings)


MIN_INTERVAL_SECONDS = overrides.MIN_INTERVAL_SECONDS


class SourceUpdate(BaseModel):
    enabled: bool | None = None
    interval_seconds: int | None = Field(default=None, ge=MIN_INTERVAL_SECONDS)
    """Send ``null`` to go back to the default interval."""


class RunOut(BaseModel):
    id: int
    source: str
    status: str
    started_at: datetime
    finished_at: datetime | None
    scraped_count: int
    new_count: int
    duplicate_count: int
    unfetched_count: int
    error: str | None


class ConfigOut(BaseModel):
    """Effective settings (secrets only as "set or not")."""

    version: str
    company_key_version: int
    db: str
    extra_sources_dir: str | None
    scheduler_enabled: bool
    tick_seconds: int
    interval_seconds: int
    jitter_ratio: float
    retention_days: int
    allow_run_now: bool
    token_set: bool
    admin_token_set: bool
    enrichment_enabled: bool
    chat_model: str
    decision_model: str
    postings: int
    companies: int
    pruned_through: int
    origins: dict[str, str]
    """Where each setting the page can change comes from: ``default``, ``env`` or ``override``."""
    lambda_role: str
    tick_period_seconds: int | None
    """On Lambda: how often a scrape pass runs (sources are scraped at the first pass after
    they are due)."""


def _source_out(row: Source, settings: Settings) -> SourceOut:
    return SourceOut(
        key=row.key,
        name=row.name,
        url=row.url,
        health=row.health,
        module_error=row.module_error,
        last_run_at=aware(row.last_run_at),
        last_success_at=aware(row.last_success_at),
        last_error=row.last_error,
        last_scraped_count=row.last_scraped_count,
        last_new_count=row.last_new_count,
        next_scrape_at=aware(row.next_scrape_at) if row.enabled else None,
        interval_seconds=row.interval_seconds or settings.interval_seconds,
        enabled=row.enabled,
        interval_override_seconds=row.interval_seconds,
    )


def get_llm(session: Annotated[Session, Depends(get_session)], settings: Annotated[Settings, Depends(get_settings)]):
    return OpenRouterClient(session, settings)


SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_effective_settings)]
BaseSettingsDep = Annotated[Settings, Depends(get_settings)]


def _config_out(session: Session, settings: Settings, base: Settings) -> ConfigOut:
    return ConfigOut(
        version=__version__,
        company_key_version=COMPANY_KEY_VERSION,
        db=_redacted(settings.db),
        extra_sources_dir=str(settings.extra_sources_dir) if settings.extra_sources_dir else None,
        scheduler_enabled=settings.scheduler_enabled,
        tick_seconds=settings.tick_seconds,
        interval_seconds=settings.interval_seconds,
        jitter_ratio=settings.jitter_ratio,
        retention_days=settings.retention_days,
        allow_run_now=settings.allow_run_now,
        token_set=bool(settings.token),
        admin_token_set=bool(settings.admin_token),
        enrichment_enabled=bool(settings.openrouter_api_key),
        chat_model=settings.openrouter_chat_model,
        decision_model=settings.openrouter_decision_model,
        postings=session.scalar(select(func.count()).select_from(Posting)) or 0,
        companies=session.scalar(select(func.count()).select_from(Company)) or 0,
        pruned_through=pruned_through(session),
        origins=overrides.origins(session, base),
        lambda_role=settings.lambda_role,
        tick_period_seconds=settings.tick_period_seconds,
    )


def _redacted(url: str) -> str:
    """The database URL without its password."""
    scheme, sep, rest = url.partition("://")
    credentials, at, host = rest.rpartition("@")
    if not sep or not at or ":" not in credentials:
        return url
    return f"{scheme}://{credentials.split(':', 1)[0]}:***@{host}"


def invoke_tick(function_name: str):
    """ "Run now" on the api Lambda: invoke the tick function (asynchronously); the source is
    flagged in the database already, so the invocation carries nothing."""

    def invoke(_key: str) -> None:
        import json

        import boto3  # the "aws" extra

        boto3.client("lambda").invoke(
            FunctionName=function_name, InvocationType="Event", Payload=json.dumps({"action": "tick"}).encode()
        )

    return invoke


LAMBDA_MAX_SECONDS = 900


def _company_out(company: Company | None) -> CompanyRef | None:
    return CompanyRef(id=company.key, name=company.name) if company is not None else None


def _posting_out(posting: Posting, include_html: bool) -> PostingOut:
    return PostingOut(
        id=posting.id,
        source=posting.source_key,
        link=posting.link,
        title=posting.title,
        company=_company_out(posting.company),
        company_raw=posting.company_raw,
        description=posting.description,
        salary=posting.salary,
        work_mode=posting.work_mode,
        first_seen_at=aware(posting.first_seen_at),
        last_seen_at=aware(posting.last_seen_at),
        enrichment=Enrichment(**posting.enrichment) if posting.enrichment else None,
        html=posting.html if include_html else None,
    )


# --- app ----------------------------------------------------------------------------------


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if settings.lambda_role:
            # Another Lambda may be mid-run: only a run older than a Lambda can last is dead.
            init_db(stale_after=timedelta(seconds=LAMBDA_MAX_SECONDS + 60))
        else:
            init_db()
        on_request = (
            invoke_tick(settings.tick_function) if settings.lambda_role == "api" and settings.tick_function else None
        )
        scheduler = Scheduler(session_factory(), settings, on_request=on_request)
        app.state.scheduler = scheduler
        loop = settings.scheduler_enabled and not settings.lambda_role
        task = asyncio.create_task(scheduler.run_forever()) if loop else None
        try:
            yield
        finally:
            if task is not None:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task

    app = FastAPI(
        title="CareerVaultHQ scraper",
        version=__version__,
        lifespan=lifespan,
        docs_url="/v1/docs",
        openapi_url="/v1/openapi.json",
    )

    @app.get("/healthz", include_in_schema=False)
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(admin_auth.router)
    if settings.lambda_role == "tick":

        @app.post("/_lambda/event", include_in_schema=False)
        def lambda_event(request: Request, event: Annotated[dict[str, Any], Body()]) -> dict[str, Any]:
            """The tick Lambda: ``{"action": "tick"}`` (the schedule, run now) makes a pass within
            ``SCRAPER_TICK_BUDGET_SECONDS``; ``{"action": "admin-reset-password", "username":
            ...}`` creates that admin or resets its password, and returns the password."""
            action = event.get("action", "tick")
            if action == "admin-reset-password":
                username = str(event.get("username") or "")
                with session_factory()() as session:
                    try:
                        password = admin_auth.reset_password(session, username)
                    except ValueError as exc:
                        raise HTTPException(400, str(exc)) from exc
                return {"username": username, "password": password}
            if action != "tick":
                raise HTTPException(400, f"unknown action: {action!r}")
            deadline = time.monotonic() + get_settings().tick_budget_seconds
            return {"actions": request.app.state.scheduler.tick(deadline=deadline)}

    v1 = Depends(require_token)

    @app.get("/v1/meta", response_model=Meta, dependencies=[v1])
    def meta(settings: SettingsDep) -> Meta:
        return Meta(
            version=__version__,
            retention_days=settings.retention_days,
            company_key_version=COMPANY_KEY_VERSION,
            capabilities=Capabilities(run_now=settings.allow_run_now, enrich=bool(settings.openrouter_api_key)),
        )

    @app.get("/v1/sources", response_model=list[SourceOut], dependencies=[v1])
    def sources(session: SessionDep, settings: SettingsDep) -> list[SourceOut]:
        return [_source_out(row, settings) for row in sync_sources(session)]

    @app.post("/v1/sources/{key}/run", status_code=202, dependencies=[v1])
    def run_now(key: str, request: Request, session: SessionDep, settings: SettingsDep) -> dict[str, str]:
        if not settings.allow_run_now:
            raise HTTPException(403, "run now is disabled on this service")
        row = session.get(Source, key)
        if row is None or row.module_error is not None:
            raise HTTPException(404, f"source {key!r} is not available")
        request.app.state.scheduler.request_run(key)
        return {"status": "queued", "source": key}

    # --- config page (operator) -----------------------------------------------------------

    admin = Depends(require_admin)

    @app.get("/", include_in_schema=False)
    @app.get("/admin", include_in_schema=False)
    def config_page() -> HTMLResponse:
        """The config page; it signs in itself (``/admin/login``) and calls ``/v1/admin``."""
        return HTMLResponse(ADMIN_PAGE.read_text(encoding="utf-8"))

    @app.get("/v1/admin/config", response_model=ConfigOut, dependencies=[admin])
    def admin_config(session: SessionDep, settings: SettingsDep, base: BaseSettingsDep) -> ConfigOut:
        return _config_out(session, settings, base)

    @app.patch("/v1/admin/settings", response_model=ConfigOut, dependencies=[admin])
    def admin_update_settings(body: overrides.SettingsPatch, session: SessionDep, base: BaseSettingsDep) -> ConfigOut:
        """Override settings (``null``: back to the environment's value). A new default
        interval re-plans the sources that use it."""
        overrides.apply(session, body)
        return _config_out(session, overrides.effective_settings(session, base), base)

    @app.delete("/v1/admin/settings/{key}", response_model=ConfigOut, dependencies=[admin])
    def admin_reset_setting(key: str, session: SessionDep, base: BaseSettingsDep) -> ConfigOut:
        """Back to the environment's value."""
        if key not in overrides.FIELDS:
            raise HTTPException(404, f"{key!r} is not a setting the page can change")
        overrides.remove(session, key)
        return _config_out(session, overrides.effective_settings(session, base), base)

    @app.get("/v1/admin/sources", response_model=list[SourceOut], dependencies=[admin])
    def admin_sources(session: SessionDep, settings: SettingsDep) -> list[SourceOut]:
        return [_source_out(row, settings) for row in sync_sources(session)]

    @app.patch("/v1/admin/sources/{key}", response_model=SourceOut, dependencies=[admin])
    def admin_update_source(key: str, body: SourceUpdate, session: SessionDep, settings: SettingsDep) -> SourceOut:
        """Turn scheduled scrapes of a source on/off and set its interval (``null`` = default).
        The scheduler re-plans the source from its last run."""
        row = session.get(Source, key)
        if row is None:
            raise HTTPException(404, f"unknown source {key!r}")
        fields = body.model_fields_set
        if "enabled" in fields and body.enabled is not None:
            row.enabled = body.enabled
        if "interval_seconds" in fields:
            row.interval_seconds = body.interval_seconds
        row.next_scrape_at = None
        session.commit()
        return _source_out(row, settings)

    @app.post("/v1/admin/sources/{key}/run", status_code=202, dependencies=[admin])
    def admin_run(key: str, request: Request, session: SessionDep) -> dict[str, str]:
        """Scrape now (even a disabled source, and even when clients may not)."""
        row = session.get(Source, key)
        if row is None or row.module_error is not None:
            raise HTTPException(404, f"source {key!r} is not available")
        request.app.state.scheduler.request_run(key)
        return {"status": "queued", "source": key}

    @app.get("/v1/admin/runs", response_model=list[RunOut], dependencies=[admin])
    def admin_runs(session: SessionDep, limit: Annotated[int, Query(ge=1, le=200)] = 30) -> list[RunOut]:
        runs = session.scalars(select(Run).order_by(Run.id.desc()).limit(limit))
        return [
            RunOut(
                id=r.id,
                source=r.source_key,
                status=r.status,
                started_at=aware(r.started_at),
                finished_at=aware(r.finished_at),
                scraped_count=r.scraped_count,
                new_count=r.new_count,
                duplicate_count=r.duplicate_count,
                unfetched_count=r.unfetched_count or 0,
                error=r.error,
            )
            for r in runs
        ]

    # --- feed -------------------------------------------------------------------------------

    @app.get("/v1/postings", response_model=PostingPageOut, dependencies=[v1])
    def postings(
        session: SessionDep,
        after: Annotated[int, Query(ge=0)] = 0,
        limit: Annotated[int, Query(ge=1, le=500)] = 200,
        source: Annotated[list[str] | None, Query()] = None,
        include_html: bool = False,
    ) -> PostingPageOut:
        page = postings_page(session, after=after, limit=limit, sources=source)
        return PostingPageOut(
            items=[_posting_out(p, include_html) for p in page.items],
            next_cursor=page.next_cursor,
            truncated=page.truncated,
        )

    @app.post("/v1/postings/{posting_id}/enrich", response_model=Enrichment, dependencies=[v1])
    def enrich_posting(
        posting_id: int, session: SessionDep, llm: Annotated[OpenRouterClient, Depends(get_llm)]
    ) -> Enrichment:
        posting = session.get(Posting, posting_id)
        if posting is None or posting.parse_error is not None:
            raise HTTPException(404, "posting not found")
        if posting.enrichment is None and not llm.configured:
            raise HTTPException(503, "enrichment is not configured (OPENROUTER_API_KEY)")
        try:
            return Enrichment(**enrich.enrich_posting(session, posting, llm))
        except LlmNotConfigured as exc:
            raise HTTPException(503, str(exc)) from exc
        except LlmError as exc:
            raise HTTPException(502, str(exc)) from exc

    @app.post("/v1/extract", response_model=ExtractOut, dependencies=[v1])
    def extract_url(body: ExtractIn, session: SessionDep) -> ExtractOut:
        try:
            job = extract.extract_job(body.url, safe_fetch.fetch_public_html)
        except safe_fetch.UnsafeURLError as exc:
            raise HTTPException(422, str(exc)) from exc
        except Exception as exc:  # noqa: BLE001 - any fetch failure is the upstream's fault
            raise HTTPException(502, f"could not fetch the page: {exc}") from exc
        company = company_for(session, job.company)
        session.commit()
        return ExtractOut(
            title=job.title,
            company=_company_out(company),
            company_raw=job.company,
            description=job.description,
            salary=job.salary,
            work_mode=job.work_mode,
            source=job.source,
        )

    return app


app = create_app()
