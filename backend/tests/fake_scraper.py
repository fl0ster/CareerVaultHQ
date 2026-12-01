"""``FakeScraper``: an in-memory scraper service with the ``ScraperClient`` interface.

Tests add sources, postings and companies, then pass it wherever a client is accepted
(``ingest_postings(client)``, ``parse_job(..., client)``) or let the ``client`` fixture
inject it into the API (``get_scraper``)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from careervault_jobparse.text.company import normalize_company_name

from app.integrations.scraper import ScraperError, ScraperUnavailable
from app.integrations.scraper.models import (
    Capabilities,
    CompanyPage,
    CompanyRef,
    Enrichment,
    Extracted,
    FeedAlias,
    FeedCompany,
    FeedSource,
    Meta,
    Posting,
    PostingPage,
)

NOW = datetime(2026, 11, 30, 12, tzinfo=UTC)


@dataclass
class FakeScraper:
    capabilities: Capabilities = field(default_factory=lambda: Capabilities(run_now=True, extract=True, enrich=True))
    feed_sources: list[FeedSource] = field(default_factory=list)
    posting_list: list[Posting] = field(default_factory=list)
    company_list: list[FeedCompany] = field(default_factory=list)
    company_changes: list[int] = field(default_factory=list)
    """Company id per change (index + 1 is the change cursor)."""
    enrichments: dict[int, Enrichment] = field(default_factory=dict)
    extracted: Extracted | ScraperError | None = None
    pruned_through: int = 0
    down: bool = False
    """Every call raises ``ScraperError`` (unreachable)."""
    calls: list[tuple[str, Any]] = field(default_factory=list)

    def _call(self, name: str, arg: Any = None) -> None:
        self.calls.append((name, arg))
        if self.down:
            raise ScraperError("scraper unreachable at http://scraper:8100: connection refused")

    # --- test setup ---------------------------------------------------------------------

    def add_source(self, key: str = "skillshot", **fields: Any) -> FeedSource:
        source = FeedSource(key=key, name=fields.pop("name", key.title()), health=fields.pop("health", "healthy"), **fields)
        self.feed_sources = [s for s in self.feed_sources if s.key != key] + [source]
        return source

    def add_company(self, name: str, *aliases: str) -> FeedCompany:
        normalized = normalize_company_name(name)
        company = next((c for c in self.company_list if c.normalized_name == normalized), None)
        if company is None:
            company = FeedCompany(id=len(self.company_list) + 100, name=name, normalized_name=normalized)
            self.company_list.append(company)
            aliases = (name, *aliases)
        for alias in aliases:
            if all(a.normalized_alias != normalize_company_name(alias) for a in company.aliases):
                company.aliases.append(
                    FeedAlias(alias=alias, normalized_alias=normalize_company_name(alias), match_kind="new", source=None)
                )
        self.company_changes.append(company.id)
        return company

    def add_posting(self, source: str = "skillshot", *, company: str | None = "ACME", **fields: Any) -> Posting:
        posting_id = (self.posting_list[-1].id if self.posting_list else 0) + 1
        posting = Posting(
            id=posting_id,
            source=source,
            link=fields.pop("link", f"https://{source}.example/jobs/{posting_id}"),
            title=fields.pop("title", f"Job {posting_id}"),
            company=self.add_company(company) if company else None,
            company_raw=company,
            description=fields.pop("description", "We need a Python developer."),
            first_seen_at=fields.pop("first_seen_at", NOW),
            **fields,
        )
        self.posting_list.append(posting)
        return posting

    # --- ScraperClient interface ----------------------------------------------------------

    def meta(self) -> Meta:
        self._call("meta")
        return Meta(version="test", retention_days=30, capabilities=self.capabilities)

    def sources(self) -> list[FeedSource]:
        self._call("sources")
        return list(self.feed_sources)

    def run(self, key: str) -> None:
        self._call("run", key)
        for i, source in enumerate(self.feed_sources):
            if source.key == key:
                self.feed_sources[i] = source.model_copy(update={"last_run_at": datetime.now(UTC)})

    def postings(
        self, *, after: int, limit: int, sources: list[str] | None = None, include_html: bool = False
    ) -> PostingPage:
        self._call("postings", (after, tuple(sources or ())))
        items = [p for p in self.posting_list if p.id > after and (not sources or p.source in sources)][:limit]
        if not include_html:
            items = [p.model_copy(update={"html": None}) for p in items]
        return PostingPage(items=items, next_cursor=items[-1].id if items else after, truncated=after < self.pruned_through)

    def companies(self, *, after: int, limit: int = 500) -> CompanyPage:
        self._call("companies", after)
        changed = self.company_changes[after:][:limit]
        by_id = {c.id: c for c in self.company_list}
        latest: dict[int, int] = {}
        for offset, company_id in enumerate(changed, start=after + 1):
            latest[company_id] = offset
        ordered = sorted(latest, key=latest.get)
        return CompanyPage(items=[by_id[i] for i in ordered], next_cursor=after + len(changed))

    def resolve_company(self, name: str) -> CompanyRef:
        self._call("resolve_company", name)
        company = self.add_company(name)
        return CompanyRef(id=company.id, name=company.name)

    def extract(self, url: str) -> Extracted:
        self._call("extract", url)
        if isinstance(self.extracted, ScraperError):
            raise self.extracted
        if self.extracted is None:
            raise ScraperError("scraper answered HTTP 502: could not fetch the page", status_code=502, detail="boom")
        return self.extracted

    def enrich(self, posting_id: int) -> Enrichment:
        self._call("enrich", posting_id)
        if posting_id not in self.enrichments:
            raise ScraperUnavailable("enrichment is not configured", status_code=503)
        return self.enrichments[posting_id]
