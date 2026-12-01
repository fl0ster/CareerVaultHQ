"""The app's own copy of the scraper's ``/v1`` contract (``scraper/openapi.json``). Unknown
fields are ignored, so the scraper can add fields without breaking older apps."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class _Model(BaseModel):
    model_config = ConfigDict(extra="ignore")


class Capabilities(_Model):
    run_now: bool = False
    extract: bool = False
    enrich: bool = False


class Meta(_Model):
    version: str
    retention_days: int
    capabilities: Capabilities


class FeedSource(_Model):
    key: str
    name: str
    url: str | None = None
    health: str
    module_error: str | None = None
    last_run_at: datetime | None = None
    last_success_at: datetime | None = None
    last_error: str | None = None
    last_scraped_count: int | None = None
    last_new_count: int | None = None
    next_scrape_at: datetime | None = None
    interval_seconds: int | None = None


class FeedAlias(_Model):
    alias: str
    normalized_alias: str
    match_kind: str
    similarity: float | None = None
    source: str | None = None
    created_at: datetime | None = None


class CompanyRef(_Model):
    id: int
    name: str


class FeedCompany(CompanyRef):
    normalized_name: str
    aliases: list[FeedAlias] = []


class Enrichment(_Model):
    technologies: list[dict[str, str]]
    interview_steps: list[dict[str, Any]]


class Posting(_Model):
    id: int
    source: str
    link: str
    title: str | None = None
    company: FeedCompany | None = None
    company_raw: str | None = None
    description: str | None = None
    salary: dict[str, Any] | None = None
    work_mode: str | None = None
    first_seen_at: datetime
    last_seen_at: datetime | None = None
    enrichment: Enrichment | None = None
    html: str | None = None


class PostingPage(_Model):
    items: list[Posting]
    next_cursor: int
    truncated: bool = False


class CompanyPage(_Model):
    items: list[FeedCompany]
    next_cursor: int


class Extracted(_Model):
    title: str
    company: CompanyRef | None = None
    company_raw: str = ""
    description: str
    salary: dict[str, Any] | None = None
    work_mode: str | None = None
    source: str | None = None
