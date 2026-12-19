"""The ``/v1`` HTTP API: the feed (postings, also by role category), the source and
category lists, extract-from-URL and enrichment for clients, and ``/v1/ingest`` for the scraper.

Auth: clients send ``Authorization: Bearer $JOB_REPOSITORY_TOKEN`` when that is set (always
set it when the repository is reachable from outside); open otherwise (bundled mode). The
scraper sends the ingest token, which is always required."""

from __future__ import annotations

import logging
import secrets
import threading
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from pica_jobparse.text.company import COMPANY_KEY_VERSION
from pica_jobparse.text.role_category import LABELS, OTHER, ROLE_CATEGORIES
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from pica_job_repository import __version__, embedding, enrich, extract, ingest, safe_fetch
from pica_job_repository.companies import company_for
from pica_job_repository.config import Settings, get_settings
from pica_job_repository.db import init_db, session_factory
from pica_job_repository.feed import category_counts, postings_page, run_pruner
from pica_job_repository.llm import LlmError, LlmNotConfigured, OpenRouterClient
from pica_job_repository.store import Company, Posting, Source, aware

log = logging.getLogger(__name__)

RoleCategory = Literal[*ROLE_CATEGORIES]

# --- contract models ----------------------------------------------------------------------


class Capabilities(BaseModel):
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
    """When the scraper runs the source next (``None`` while disabled)."""
    interval_seconds: int | None
    """Effective time between scrapes, as the scraper reported it."""
    enabled: bool = True
    """Scheduled scrapes on (the scraper's config page); a disabled source's postings stay in the feed."""


class CompanyRef(BaseModel):
    id: str
    """``pica_jobparse.text.company.company_key`` of the name: the same in every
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
    role_category: str
    """Our role category (``GET /v1/categories``), translated from the board's label or the title."""
    role_category_raw: str | None
    """The board's own category label, before translation (``None`` when the page states none)."""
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


class CategoryOut(BaseModel):
    key: str
    """What ``role_category`` holds and ``GET /v1/postings/by-category?category=`` takes."""
    label: str
    count: int
    """Postings of this category currently in the feed."""


class ExtractIn(BaseModel):
    url: str = Field(min_length=1, max_length=2048)


class ExtractOut(BaseModel):
    title: str
    company: CompanyRef | None
    company_raw: str
    description: str
    salary: dict[str, Any] | None
    work_mode: str | None
    role_category: str
    role_category_raw: str | None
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
    """Feed clients: ``JOB_REPOSITORY_TOKEN`` (open when unset)."""
    _check_bearer(settings.token, authorization)


def require_ingest(
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    """The scraper: the ingest token (never open)."""
    _check_bearer(settings.effective_ingest_token(), authorization)


class SourceStatusIn(BaseModel):
    """The scraper's view of one source (``PUT /v1/ingest/sources/{key}``)."""

    name: str = Field(min_length=1, max_length=128)
    url: str | None = Field(default=None, max_length=2048)
    module_error: str | None = None
    last_run_at: datetime | None = None
    last_success_at: datetime | None = None
    last_error: str | None = None
    last_scraped_count: int | None = None
    last_new_count: int | None = None
    consecutive_failures: int = 0
    enabled: bool = True
    interval_seconds: int | None = None
    """Effective time between scrapes."""
    next_scrape_at: datetime | None = None


class SeenIn(BaseModel):
    links: list[str] = Field(max_length=10_000)


class SeenOut(BaseModel):
    unknown: list[str]
    """Links not stored yet: fetch these pages and push them."""


class PostingIn(BaseModel):
    source: str = Field(min_length=1, max_length=64)
    link: str = Field(min_length=1, max_length=2048)
    html: str = Field(min_length=1, max_length=5_000_000)


class EmbeddableIn(BaseModel):
    url: str = Field(min_length=1, max_length=2048)


class EmbeddableOut(BaseModel):
    embeddable: bool
    """The page's headers let any site show it in an iframe."""


class IngestOut(BaseModel):
    status: str
    """``new``, ``known`` (link stored before) or ``duplicate`` (same offer under another link)."""
    id: int | None


def _source_out(row: Source) -> SourceOut:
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
        interval_seconds=row.interval_seconds,
        enabled=row.enabled,
    )


def get_llm(session: Annotated[Session, Depends(get_session)], settings: Annotated[Settings, Depends(get_settings)]):
    return OpenRouterClient(session, settings)


SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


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
        role_category=posting.role_category or OTHER,
        role_category_raw=posting.role_category_raw,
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
        settings.effective_ingest_token()  # create the token file now, for a bundled scraper
        stop = threading.Event()
        pruner = threading.Thread(
            target=run_pruner, args=(session_factory(), settings.retention_days, stop), name="pruner", daemon=True
        )
        pruner.start()
        try:
            yield
        finally:
            stop.set()
            pruner.join(timeout=10)

    app = FastAPI(
        title="Pica job repository",
        version=__version__,
        lifespan=lifespan,
        # A token-protected (remote) repository does not show its API to anonymous callers.
        docs_url=None if settings.token else "/v1/docs",
        openapi_url=None if settings.token else "/v1/openapi.json",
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
            company_key_version=COMPANY_KEY_VERSION,
            capabilities=Capabilities(enrich=bool(settings.openrouter_api_key)),
        )

    @app.get("/v1/sources", response_model=list[SourceOut], dependencies=[v1])
    def sources(session: SessionDep) -> list[SourceOut]:
        return [_source_out(row) for row in session.scalars(select(Source).order_by(Source.key))]

    # --- ingest (the scraper) ---------------------------------------------------------------

    ingest_auth = Depends(require_ingest)

    @app.put("/v1/ingest/sources/{key}", response_model=SourceOut, dependencies=[ingest_auth])
    def ingest_source(key: str, body: SourceStatusIn, session: SessionDep) -> SourceOut:
        return _source_out(ingest.upsert_source(session, key, body.model_dump()))

    @app.post("/v1/ingest/sources/{key}/seen", response_model=SeenOut, dependencies=[ingest_auth])
    def ingest_seen(key: str, body: SeenIn, session: SessionDep) -> SeenOut:
        """Marks the stored links as still listed and returns the others."""
        return SeenOut(unknown=ingest.seen(session, key, body.links))

    @app.post("/v1/ingest/postings", response_model=IngestOut, dependencies=[ingest_auth])
    def ingest_posting(body: PostingIn, session: SessionDep) -> IngestOut:
        status, posting_id = ingest.ingest_posting(session, body.source, body.link, body.html)
        return IngestOut(status=status, id=posting_id)

    # --- feed -------------------------------------------------------------------------------

    @app.get("/v1/postings", response_model=PostingPageOut, dependencies=[v1])
    def postings(
        session: SessionDep,
        after: Annotated[int, Query(ge=0)] = 0,
        limit: Annotated[int, Query(ge=1, le=500)] = 200,
        source: Annotated[list[str] | None, Query()] = None,
        include_html: bool = False,
    ) -> PostingPageOut:
        page = postings_page(session, after=after, limit=limit, sources=source, include_html=include_html)
        return PostingPageOut(
            items=[_posting_out(p, include_html) for p in page.items],
            next_cursor=page.next_cursor,
            truncated=page.truncated,
        )

    @app.get("/v1/postings/by-category", response_model=PostingPageOut, dependencies=[v1])
    def postings_by_category(
        session: SessionDep,
        category: Annotated[list[RoleCategory], Query(min_length=1)],
        after: Annotated[int, Query(ge=0)] = 0,
        limit: Annotated[int, Query(ge=1, le=500)] = 200,
        source: Annotated[list[str] | None, Query()] = None,
        include_html: bool = False,
    ) -> PostingPageOut:
        """The feed of the given role categories (``category=`` repeated for several). The
        cursor works as in ``/v1/postings``: keep one per category set."""
        page = postings_page(
            session, after=after, limit=limit, sources=source, categories=list(category), include_html=include_html
        )
        return PostingPageOut(
            items=[_posting_out(p, include_html) for p in page.items],
            next_cursor=page.next_cursor,
            truncated=page.truncated,
        )

    @app.get("/v1/categories", response_model=list[CategoryOut], dependencies=[v1])
    def categories(session: SessionDep) -> list[CategoryOut]:
        """Every role category (a fixed, coarse set shared by all boards), with how many
        postings of it the feed holds now; categories without postings included."""
        counts = category_counts(session)
        return [CategoryOut(key=key, label=LABELS[key], count=counts.get(key, 0)) for key in ROLE_CATEGORIES]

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
            role_category=job.role_category,
            role_category_raw=job.role_category_raw or None,
            source=job.source,
        )

    @app.post("/v1/embeddable", response_model=EmbeddableOut, dependencies=[v1])
    def embeddable_url(body: EmbeddableIn) -> EmbeddableOut:
        try:
            url, headers = safe_fetch.fetch_public_headers(body.url)
        except safe_fetch.UnsafeURLError as exc:
            raise HTTPException(422, str(exc)) from exc
        except Exception as exc:  # noqa: BLE001 - a page that cannot be checked is not embedded
            log.info("Could not check whether %s can be embedded: %s", body.url, exc)
            return EmbeddableOut(embeddable=False)
        return EmbeddableOut(embeddable=embedding.allows_embedding(url, headers))

    return app


app = create_app()
