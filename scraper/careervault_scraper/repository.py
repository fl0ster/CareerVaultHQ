"""Client of the job repository's ``/v1/ingest`` API: everything the scraper finds goes
there, with the ingest token (``SCRAPER_INGEST_TOKEN`` or the bundled token file)."""

from __future__ import annotations

import logging
from datetime import datetime
from functools import lru_cache
from typing import Any

import httpx

from careervault_scraper.config import Settings, get_settings
from careervault_scraper.store import Source, aware

log = logging.getLogger(__name__)


def _iso(value: datetime | None) -> str | None:
    return aware(value).isoformat() if value is not None else None


class RepositoryClient:
    def __init__(self, settings: Settings | None = None, *, transport: httpx.BaseTransport | None = None) -> None:
        self.settings = settings or get_settings()
        self._http = httpx.Client(
            base_url=self.settings.repository_url, timeout=self.settings.repository_timeout, transport=transport
        )

    def _call(self, method: str, path: str, body: dict[str, Any]) -> Any:
        # The token is read per call: a bundled repository may create its file after we start.
        headers = {"Authorization": f"Bearer {self.settings.effective_ingest_token()}"}
        response = self._http.request(method, path, json=body, headers=headers)
        response.raise_for_status()
        return response.json()

    def report(self, row: Source) -> None:
        """Send the source's status (health, last run, plan): the repository serves it on ``/v1/sources``."""
        self._call(
            "PUT",
            f"/v1/ingest/sources/{row.key}",
            {
                "name": row.name,
                "url": row.url,
                "module_error": row.module_error,
                "last_run_at": _iso(row.last_run_at),
                "last_success_at": _iso(row.last_success_at),
                "last_error": row.last_error,
                "last_scraped_count": row.last_scraped_count,
                "last_new_count": row.last_new_count,
                "consecutive_failures": row.consecutive_failures or 0,
                "enabled": row.enabled,
                "interval_seconds": row.interval_seconds or self.settings.interval_seconds,
                "next_scrape_at": _iso(row.next_scrape_at) if row.enabled else None,
            },
        )

    def seen(self, key: str, links: list[str]) -> list[str]:
        """The links of a listing the repository does not have yet (it marks the rest as seen)."""
        return self._call("POST", f"/v1/ingest/sources/{key}/seen", {"links": links})["unknown"]

    def push(self, key: str, link: str, html: str) -> str:
        """Store one raw job page: ``"new"``, ``"known"`` or ``"duplicate"``."""
        return self._call("POST", "/v1/ingest/postings", {"source": key, "link": link, "html": html})["status"]

    def try_report(self, row: Source) -> None:
        """``report``, logging instead of raising: a status is re-sent after the next run."""
        try:
            self.report(row)
        except Exception as exc:  # noqa: BLE001 - the repository may be down; scraping goes on
            log.warning("Reporting source %s to the repository failed: %s", row.key, exc)


@lru_cache
def get_client() -> RepositoryClient:
    return RepositoryClient()
