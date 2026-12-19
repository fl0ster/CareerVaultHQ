"""HTTP client of the scraper's ``/v1`` API (``Settings.scraper_url``, bearer
``Settings.scraper_token``). The app only ever talks to the scraper through this client,
whether the scraper is bundled in docker-compose or a remote service."""

from __future__ import annotations

from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.config import Settings, get_settings
from app.integrations.scraper.models import (
    Category,
    Embeddable,
    Enrichment,
    Extracted,
    FeedSource,
    Meta,
    PostingPage,
)

M = TypeVar("M", bound=BaseModel)


class ScraperError(Exception):
    """The scraper could not be reached or answered with an error."""

    def __init__(self, message: str, *, status_code: int | None = None, detail: str | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.detail = detail or message


class ScraperUnavailable(ScraperError):
    """The scraper answered 503: the feature (e.g. enrichment) is not configured there."""


class ScraperClient:
    def __init__(self, settings: Settings | None = None, *, transport: httpx.BaseTransport | None = None) -> None:
        self.settings = settings or get_settings()
        self._transport = transport

    def _request(self, method: str, path: str, *, timeout: float | None = None, **kwargs: Any) -> Any:
        headers = {"Authorization": f"Bearer {self.settings.scraper_token}"} if self.settings.scraper_token else {}
        url = f"{self.settings.scraper_url.rstrip('/')}{path}"
        try:
            with httpx.Client(timeout=timeout or self.settings.scraper_timeout, transport=self._transport) as client:
                response = client.request(method, url, headers=headers, **kwargs)
        except httpx.HTTPError as exc:
            raise ScraperError(f"scraper unreachable at {self.settings.scraper_url}: {exc}") from exc
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail")
            except ValueError:
                detail = None
            detail = detail if isinstance(detail, str) else response.text[:300]
            error = ScraperUnavailable if response.status_code == 503 else ScraperError
            raise error(
                f"scraper answered HTTP {response.status_code}: {detail}", status_code=response.status_code, detail=detail
            )
        try:
            return response.json()
        except ValueError as exc:
            raise ScraperError("scraper answered with invalid JSON") from exc

    def _parse(self, model: type[M], data: Any) -> M:
        try:
            return model.model_validate(data)
        except ValidationError as exc:
            raise ScraperError(f"unexpected scraper response: {exc}") from exc

    def meta(self) -> Meta:
        return self._parse(Meta, self._request("GET", "/v1/meta"))

    def sources(self) -> list[FeedSource]:
        return [self._parse(FeedSource, row) for row in self._request("GET", "/v1/sources")]

    def postings(
        self, *, after: int, limit: int, sources: list[str] | None = None, include_html: bool = False
    ) -> PostingPage:
        params: dict[str, Any] = {"after": after, "limit": limit, "include_html": include_html}
        if sources:
            params["source"] = sources
        return self._parse(PostingPage, self._request("GET", "/v1/postings", params=params))

    def categories(self) -> list[Category]:
        """Every role category with its posting count (empty ones included)."""
        return [self._parse(Category, row) for row in self._request("GET", "/v1/categories")]

    def postings_by_category(
        self,
        *,
        categories: list[str],
        after: int,
        limit: int,
        sources: list[str] | None = None,
        include_html: bool = False,
    ) -> PostingPage:
        """Like :meth:`postings`, only the postings in ``categories`` (at least one). Keep one
        cursor per set of categories: the cursor only means something for the same filter."""
        if not categories:
            raise ValueError("at least one category is required")
        params: dict[str, Any] = {"category": categories, "after": after, "limit": limit, "include_html": include_html}
        if sources:
            params["source"] = sources
        return self._parse(PostingPage, self._request("GET", "/v1/postings/by-category", params=params))

    def extract(self, url: str) -> Extracted:
        return self._parse(Extracted, self._request("POST", "/v1/extract", json={"url": url}))

    def embeddable(self, url: str) -> bool:
        """Whether the page at ``url`` lets other sites show it in an iframe."""
        return self._parse(Embeddable, self._request("POST", "/v1/embeddable", json={"url": url})).embeddable

    def enrich(self, posting_id: int) -> Enrichment:
        # LLM calls on the scraper side: allow as long as the app's own OpenRouter timeout.
        data = self._request("POST", f"/v1/postings/{posting_id}/enrich", timeout=self.settings.openrouter_timeout * 4)
        return self._parse(Enrichment, data)


def get_scraper() -> ScraperClient:
    """FastAPI dependency (overridden in tests)."""
    return ScraperClient()
