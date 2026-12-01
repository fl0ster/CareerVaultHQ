"""The ``/v1`` HTTP API: the feed (postings, companies), the source list, run now,
extract-from-URL and enrichment. Auth: ``Authorization: Bearer $SCRAPER_TOKEN`` when the
token is set (always set it for a managed service); open otherwise (bundled mode)."""

from __future__ import annotations

import asyncio
import logging
import secrets
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, suppress
from datetime import datetime
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from careervault_scraper import __version__, enrich, extract, safe_fetch
from careervault_scraper.catalog import sync_sources
from careervault_scraper.companies import resolve_company
from careervault_scraper.config import Settings, get_settings
from careervault_scraper.db import init_db, session_factory
from careervault_scraper.feed import companies_page, postings_page
from careervault_scraper.llm import LlmError, LlmNotConfigured, OpenRouterClient
from careervault_scraper.scheduler import Scheduler
from careervault_scraper.store import Company, Posting, Source, aware

log = logging.getLogger(__name__)

# --- contract models ----------------------------------------------------------------------


class Capabilities(BaseModel):
    run_now: bool
    extract: bool = True
    enrich: bool


class Meta(BaseModel):
    version: str
    retention_days: int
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
    interval_seconds: int


class CompanyRef(BaseModel):
    id: int
    name: str


class AliasOut(BaseModel):
    alias: str
    """The spelling exactly as it appeared."""
    normalized_alias: str
    match_kind: str
    """How it was attached: ``new``, ``exact`` or ``fuzzy``."""
    similarity: float | None
    """Score of the fuzzy match that attached it."""
    source: str | None
    """Key of the source the spelling was first seen on."""
    created_at: datetime


class CompanyOut(CompanyRef):
    normalized_name: str
    aliases: list[AliasOut]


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
    company: CompanyOut | None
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


class CompanyPageOut(BaseModel):
    items: list[CompanyOut]
    next_cursor: int


class ResolveIn(BaseModel):
    name: str = Field(min_length=1, max_length=256)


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


def require_token(
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    if not settings.token:
        return
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not secrets.compare_digest(token.encode(), settings.token.encode()):
        raise HTTPException(401, "invalid or missing bearer token", headers={"WWW-Authenticate": "Bearer"})


def get_llm(session: Annotated[Session, Depends(get_session)], settings: Annotated[Settings, Depends(get_settings)]):
    return OpenRouterClient(session, settings)


SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def _company_out(company: Company | None) -> CompanyOut | None:
    if company is None:
        return None
    return CompanyOut(
        id=company.id,
        name=company.name,
        normalized_name=company.normalized_name,
        aliases=[
            AliasOut(
                alias=a.alias,
                normalized_alias=a.normalized_alias,
                match_kind=a.match_kind,
                similarity=a.similarity,
                source=a.source_key,
                created_at=aware(a.created_at),
            )
            for a in company.aliases
        ],
    )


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
        init_db()
        scheduler = Scheduler(session_factory(), settings)
        app.state.scheduler = scheduler
        task = asyncio.create_task(scheduler.run_forever()) if settings.scheduler_enabled else None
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

    v1 = Depends(require_token)

    @app.get("/v1/meta", response_model=Meta, dependencies=[v1])
    def meta(settings: SettingsDep) -> Meta:
        return Meta(
            version=__version__,
            retention_days=settings.retention_days,
            capabilities=Capabilities(run_now=settings.allow_run_now, enrich=bool(settings.openrouter_api_key)),
        )

    @app.get("/v1/sources", response_model=list[SourceOut], dependencies=[v1])
    def sources(session: SessionDep, settings: SettingsDep) -> list[SourceOut]:
        return [
            SourceOut(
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
                next_scrape_at=aware(row.next_scrape_at),
                interval_seconds=settings.interval_seconds,
            )
            for row in sync_sources(session)
        ]

    @app.post("/v1/sources/{key}/run", status_code=202, dependencies=[v1])
    def run_now(key: str, request: Request, session: SessionDep, settings: SettingsDep) -> dict[str, str]:
        if not settings.allow_run_now:
            raise HTTPException(403, "run now is disabled on this service")
        row = session.get(Source, key)
        if row is None or row.module_error is not None:
            raise HTTPException(404, f"source {key!r} is not available")
        request.app.state.scheduler.request_run(key)
        return {"status": "queued", "source": key}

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

    @app.get("/v1/companies", response_model=CompanyPageOut, dependencies=[v1])
    def companies(
        session: SessionDep,
        after: Annotated[int, Query(ge=0)] = 0,
        limit: Annotated[int, Query(ge=1, le=1000)] = 500,
    ) -> CompanyPageOut:
        page = companies_page(session, after=after, limit=limit)
        return CompanyPageOut(items=[_company_out(c) for c in page.items], next_cursor=page.next_cursor)

    @app.post("/v1/companies/resolve", response_model=CompanyRef, dependencies=[v1])
    def resolve(body: ResolveIn, session: SessionDep) -> CompanyRef:
        match = resolve_company(session, body.name)
        if match is None:
            raise HTTPException(422, "company name is empty")
        session.commit()
        return CompanyRef(id=match.company.id, name=match.company.name)

    @app.post("/v1/extract", response_model=ExtractOut, dependencies=[v1])
    def extract_url(body: ExtractIn, session: SessionDep) -> ExtractOut:
        try:
            job = extract.extract_job(body.url, safe_fetch.fetch_public_html)
        except safe_fetch.UnsafeURLError as exc:
            raise HTTPException(422, str(exc)) from exc
        except Exception as exc:  # noqa: BLE001 - any fetch failure is the upstream's fault
            raise HTTPException(502, f"could not fetch the page: {exc}") from exc
        match = resolve_company(session, job.company) if job.company else None
        session.commit()
        return ExtractOut(
            title=job.title,
            company=CompanyRef(id=match.company.id, name=match.company.name) if match else None,
            company_raw=job.company,
            description=job.description,
            salary=job.salary,
            work_mode=job.work_mode,
            source=job.source,
        )

    return app


app = create_app()
