"""Plain HTTP fetching of job-board pages (known domains only; user URLs go through
the job repository's ``safe_fetch``)."""

from __future__ import annotations

import logging
from functools import lru_cache

import httpx

log = logging.getLogger(__name__)

FETCH_TIMEOUT = 20

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
}


class RateLimited(Exception):
    """The board answered HTTP 429 (Too Many Requests) for this URL."""


@lru_cache
def _client() -> httpx.Client:
    """One client for the process: kept-alive connections save a TCP + TLS handshake per page."""
    return httpx.Client(headers=HEADERS, follow_redirects=True, timeout=FETCH_TIMEOUT)


def fetch_html(url: str) -> str:
    resp = _client().get(url)
    resp.raise_for_status()
    return resp.text


def fetch_page(url: str) -> str:
    """Raw HTML of a job page; ``""`` when it could not be fetched. Raises ``RateLimited``
    on HTTP 429, so a scrape stops instead of hammering the board."""
    try:
        return fetch_html(url)
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 429:
            raise RateLimited(url) from exc
        log.warning("fetch %s: %s", url, exc)
        return ""
    except Exception as exc:  # noqa: BLE001 - a missing page must not fail the run
        log.warning("fetch %s: %s", url, exc)
        return ""
