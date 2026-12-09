"""The scraper's own HTTP surface: its config page (``/``) and ``/v1/admin`` (sources on or
off, intervals, run now, recent runs). Auth: ``Authorization: Bearer $SCRAPER_ADMIN_TOKEN``
when set; open otherwise (bundled on a LAN). Clients read jobs from the job repository."""

from __future__ import annotations

import asyncio
import logging
import os
import secrets
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, suppress
from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from careervault_scraper import __version__
from careervault_scraper.catalog import sync_sources
from careervault_scraper.config import Settings, get_settings
from careervault_scraper.db import init_db, session_factory
from careervault_scraper.scheduler import Scheduler
from careervault_scraper.store import Run, Source, aware

log = logging.getLogger(__name__)

ADMIN_PAGE = Path(__file__).with_name("static") / "admin.html"
MIN_INTERVAL_SECONDS = 15 * 60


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
    interval_override_seconds: int | None = None
    """The source's own interval (``None``: ``SCRAPER_INTERVAL_SECONDS`` applies)."""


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
    db: str
    repository_url: str
    ingest_token_set: bool
    extra_sources_dir: str | None
    scheduler_enabled: bool
    tick_seconds: int
    interval_seconds: int
    jitter_ratio: float
    admin_token_set: bool


def get_session() -> Iterator[Session]:
    with session_factory()() as session:
        yield session


def require_admin(
    settings: Annotated[Settings, Depends(get_settings)],
    authorization: Annotated[str | None, Header()] = None,
) -> None:
    """``SCRAPER_ADMIN_TOKEN`` (open when unset)."""
    if not settings.admin_token:
        return
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not secrets.compare_digest(token.encode(), settings.admin_token.encode()):
        raise HTTPException(401, "invalid or missing bearer token", headers={"WWW-Authenticate": "Bearer"})


SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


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

    app = FastAPI(title="CareerVaultHQ scraper", version=__version__, lifespan=lifespan, docs_url=None, redoc_url=None)

    @app.get("/healthz", include_in_schema=False)
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    admin = Depends(require_admin)

    @app.get("/", include_in_schema=False)
    @app.get("/admin", include_in_schema=False)
    def config_page() -> HTMLResponse:
        """The config page; it asks for the admin token itself and calls ``/v1/admin``."""
        return HTMLResponse(ADMIN_PAGE.read_text(encoding="utf-8"))

    @app.get("/v1/admin/config", response_model=ConfigOut, dependencies=[admin])
    def admin_config(settings: SettingsDep) -> ConfigOut:
        return ConfigOut(
            version=__version__,
            db=settings.db,
            repository_url=settings.repository_url,
            ingest_token_set=bool(settings.effective_ingest_token()),
            extra_sources_dir=os.environ.get("JOB_SOURCES_DIR", "/sources"),
            scheduler_enabled=settings.scheduler_enabled,
            tick_seconds=settings.tick_seconds,
            interval_seconds=settings.interval_seconds,
            jitter_ratio=settings.jitter_ratio,
            admin_token_set=bool(settings.admin_token),
        )

    @app.get("/v1/admin/sources", response_model=list[SourceOut], dependencies=[admin])
    def admin_sources(session: SessionDep, settings: SettingsDep) -> list[SourceOut]:
        return [_source_out(row, settings) for row in sync_sources(session)]

    @app.patch("/v1/admin/sources/{key}", response_model=SourceOut, dependencies=[admin])
    def admin_update_source(key: str, body: SourceUpdate, session: SessionDep, settings: SettingsDep) -> SourceOut:
        """Turn scheduled scrapes of a source on/off and set its interval (``null`` = default).
        The scheduler re-plans the source from its last run (and reports it to the repository)."""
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
        """Scrape now (even a disabled source)."""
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

    return app


app = create_app()
