"""One scrape of one source: fetch the listing, ask the job repository which links it does
not have yet, fetch those job pages and push them raw. The repository parses, deduplicates
and stores them (and marks the links it already has as still listed)."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from types import ModuleType

import httpx
from careervault_jobsources import fetch
from careervault_jobsources.sources import load_source
from sqlalchemy.orm import Session

from careervault_scraper import repository
from careervault_scraper.catalog import apply_run_result
from careervault_scraper.store import Run, Source

log = logging.getLogger(__name__)

PAGE_DELAY = 0.5
"""Seconds between two job-page fetches of a run (a source may set its own ``JOB_PAGE_DELAY``),
to stay under boards' rate limits."""


def _module_fetcher(module: ModuleType | None) -> Callable[[str], str] | None:
    """The source's ``fetch_page(url)`` hook, made to return ``""`` instead of raising (an
    unfetched page is retried on the next run). An HTTP 429 becomes ``fetch.RateLimited``."""
    hook = getattr(module, "fetch_page", None)
    if not callable(hook):
        return None

    def fetch_link(url: str) -> str:
        try:
            return hook(url) or ""
        except fetch.RateLimited:
            raise
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 429:
                raise fetch.RateLimited(url) from exc
            log.warning("fetch_page(%s): %s", url, exc)
            return ""
        except Exception:  # noqa: BLE001 - a missing page must not fail the run
            log.exception("fetch_page(%s) failed", url)
            return ""

    return fetch_link


@dataclass
class RunResult:
    source: str
    ok: bool
    error: str | None = None
    scraped: int = 0
    new: int = 0
    duplicates: int = 0
    unfetched: int = 0
    """New links whose page could not be fetched or pushed (retried on the next run)."""
    rate_limited: bool = False
    """The board answered HTTP 429: the run stopped fetching pages (the rest wait for the next run)."""


def _page_delay(module: ModuleType | None) -> float:
    """Seconds between two page fetches: the source's ``JOB_PAGE_DELAY``, else ``PAGE_DELAY``."""
    value = getattr(module, "JOB_PAGE_DELAY", None)
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else PAGE_DELAY


def run_source(session: Session, key: str, *, fetch_page: Callable[[str], str] | None = None) -> RunResult:
    """Scrape source ``key`` once and push its new pages to the repository. Never raises for
    a failing source (or an unreachable repository): the failure is recorded on its row and
    in the result.

    The run's counts are committed after every page, so the config page sees a long run
    progress. Job pages come from ``fetch_page`` when given, else from the source's own
    ``fetch_page`` hook, else from ``careervault_jobsources.fetch.fetch_page``. A board that
    answers HTTP 429 stops the run's page fetching; the remaining links wait for the next run."""
    source = session.get(Source, key)
    if source is None:
        raise ValueError(f"unknown source: {key!r}")
    run = Run(source_key=key)
    session.add(run)
    session.commit()
    result = RunResult(source=key, ok=True)
    now = datetime.now(UTC)

    try:
        _scrape(session, key, run, result, fetch_page)
    except Exception as exc:  # noqa: BLE001 - recorded on the source and the run
        log.exception("Run of source %r failed", key)
        session.rollback()
        result.ok, result.error = False, result.error or f"{type(exc).__name__}: {exc}"

    try:
        apply_run_result(source, ok=result.ok, error=result.error, scraped=result.scraped, new=result.new, now=now)
        _count(run, result)
        run.status = "finished" if result.ok else "failed"
        run.error = result.error
        run.finished_at = datetime.now(UTC)
        session.commit()
    except Exception:  # noqa: BLE001 - never raise; the run row stays "running" until restart
        log.exception("Recording the run of source %r failed", key)
        session.rollback()
    log.info(
        "Source %s: %d listed, %d new, %d duplicates, %d unfetched%s",
        key,
        result.scraped,
        result.new,
        result.duplicates,
        result.unfetched,
        " (rate limited)" if result.rate_limited else "",
    )
    return result


def _count(run: Run, result: RunResult) -> None:
    run.scraped_count, run.new_count = result.scraped, result.new
    run.duplicate_count, run.unfetched_count = result.duplicates, result.unfetched


def _scrape(session: Session, key: str, run: Run, result: RunResult, fetch_page: Callable[[str], str] | None) -> None:
    try:
        module = load_source(key)
        listings = module.fetch_jobs()
    except Exception as exc:  # noqa: BLE001 - recorded on the source
        log.exception("Source %r failed", key)
        result.ok, result.error = False, f"{type(exc).__name__}: {exc}"
        return

    links = list(dict.fromkeys(job["link"] for job in listings if job.get("link")))
    result.scraped = len(links)
    client = repository.get_client()
    new_links = client.seen(key, links)  # an unreachable repository fails the run here
    result.duplicates += len(links) - len(new_links)
    _count(run, result)
    session.commit()

    fetch_link = fetch_page or _module_fetcher(module) or fetch.fetch_page
    delay = _page_delay(module) if fetch_page is None else 0.0
    for index, link in enumerate(new_links):
        if index and delay > 0:
            time.sleep(delay)
        try:
            html = fetch_link(link)
        except fetch.RateLimited:
            log.warning("Source %s is rate limited; %d links left for the next run", key, len(new_links) - index)
            result.rate_limited = True
            result.unfetched += len(new_links) - index
            break
        if not html:  # usually transient: not pushed, so the next run retries the link
            result.unfetched += 1
            continue
        try:
            status = client.push(key, link, html)
        except httpx.HTTPError as exc:
            log.warning("Pushing %s failed (%s); it is retried on the next run", link, exc)
            result.unfetched += 1
            continue
        if status == "new":
            result.new += 1
        else:  # "duplicate" (same offer, other link) or "known"
            result.duplicates += 1
        _count(run, result)
        session.commit()
