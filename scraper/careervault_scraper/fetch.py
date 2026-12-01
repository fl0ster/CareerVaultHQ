"""Plain HTTP fetching of job-board pages (known domains only; user URLs go through
``careervault_scraper.safe_fetch``)."""

from __future__ import annotations

import logging

import httpx

log = logging.getLogger(__name__)

FETCH_TIMEOUT = 20

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
}


def fetch_html(url: str) -> str:
    resp = httpx.get(url, headers=HEADERS, follow_redirects=True, timeout=FETCH_TIMEOUT)
    resp.raise_for_status()
    return resp.text


def fetch_page(url: str) -> str:
    """Raw HTML of a job page; ``""`` when it could not be fetched."""
    try:
        return fetch_html(url)
    except Exception as exc:  # noqa: BLE001 - a missing page must not fail the run
        log.warning("fetch %s: %s", url, exc)
        return ""
