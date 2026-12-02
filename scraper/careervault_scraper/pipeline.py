"""One scrape of one source: fetch the listing, fetch each new job page, parse it, resolve
its company, deduplicate and store it as a ``Posting``.

Dedupe: a link already stored is a duplicate (its ``last_seen_at`` is refreshed, which
keeps it from being pruned while it is still listed); so is the same offer published under
several links in one run (link domain + title + company key), which
some boards do once per location.
"""

from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from types import ModuleType
from typing import Any
from urllib.parse import urlparse

import httpx
from careervault_jobparse.text.company import company_key
from careervault_jobparse.text.salary import salary_from_text
from careervault_jobparse.text.work_mode import WORK_MODES, work_mode_from_text
from sqlalchemy import select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from careervault_scraper import fetch
from careervault_scraper.catalog import apply_run_result
from careervault_scraper.companies import company_for
from careervault_scraper.sources import load_source
from careervault_scraper.store import Posting, Run, Source

log = logging.getLogger(__name__)

PAGE_DELAY = 0.5
"""Seconds between two job-page fetches of a run (a source may set its own ``JOB_PAGE_DELAY``),
to stay under boards' rate limits."""

FIELDS = ("title", "company", "description")
"""Fields every source parses with its ``parse_<field>(html)`` hook."""


def normalize_title(title: str | None) -> str:
    """Title as compared for duplicates: whitespace collapsed, lowercased."""
    return re.sub(r"\s+", " ", title or "").strip().lower()


def link_domain(link: str) -> str:
    """Domain of ``link``, lowercased and without a leading ``www.``."""
    return urlparse(link).netloc.lower().removeprefix("www.")


OfferKey = tuple[str, str, str]
"""``(link domain, normalized title, company key)``."""


@dataclass
class ParsedPage:
    title: str = ""
    company: str = ""
    description: str = ""
    salary: dict[str, Any] | None = None
    work_mode: str | None = None
    error: str | None = None


def _optional(module: ModuleType, hook: str, html: str, fallback: Callable[[], Any]) -> Any:
    """``module.<hook>(html)`` when defined and it finds something, else ``fallback()``;
    a failing parser yields ``None`` instead of failing the posting."""
    parser = getattr(module, hook, None)
    try:
        if parser is not None and html:
            value = parser(html)
            if value:
                return value
        return fallback()
    except Exception:  # noqa: BLE001 - optional fields must not fail the parse
        log.exception("%s failed", hook)
        return None


def parse_page(module: ModuleType, html: str) -> ParsedPage:
    """Every field of a job page, parsed with the source's hooks. A page that cannot be
    parsed (a required hook raising) comes back with ``error`` set."""
    page = ParsedPage()
    try:
        for name in FIELDS:
            setattr(page, name, (getattr(module, f"parse_{name}")(html) or "").strip())
    except Exception as exc:  # noqa: BLE001 - one broken page must not stop the run
        log.exception("Parsing a page failed")
        return ParsedPage(error=f"{type(exc).__name__}: {exc}")
    page.salary = _optional(module, "parse_salary", html, lambda: salary_from_text(page.description)) or None
    mode = _optional(module, "parse_work_mode", html, lambda: work_mode_from_text(page.description))
    if mode is not None and mode not in WORK_MODES:
        log.warning("Unknown work mode %r", mode)
        mode = None
    page.work_mode = mode
    return page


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
    """New links whose page could not be fetched or stored (retried on the next run)."""
    rate_limited: bool = False
    """The board answered HTTP 429: the run stopped fetching pages (the rest wait for the next run)."""
    posting_ids: list[int] = field(default_factory=list)


def _page_delay(module: ModuleType | None) -> float:
    """Seconds between two page fetches: the source's ``JOB_PAGE_DELAY``, else ``PAGE_DELAY``."""
    value = getattr(module, "JOB_PAGE_DELAY", None)
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else PAGE_DELAY


def run_source(session: Session, key: str, *, fetch_page: Callable[[str], str] | None = None) -> RunResult:
    """Scrape source ``key`` once and store its new postings. Never raises for a failing
    source: the failure is recorded on its row and in the result.

    Every posting is committed as soon as it is parsed (and the run's counts with it), so
    the feed and the config page see a long run progress, and no write transaction stays
    open while a page is fetched: other writers never wait on a scrape.

    Job pages come from ``fetch_page`` when given, else from the source's own
    ``fetch_page`` hook, else from ``careervault_scraper.fetch.fetch_page``. A board that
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
        _scrape(session, key, run, result, now, fetch_page)
    except Exception as exc:  # noqa: BLE001 - recorded on the source and the run
        log.exception("Run of source %r failed", key)
        session.rollback()
        result.ok, result.error = False, result.error or f"{type(exc).__name__}: {exc}"

    result.new = len(result.posting_ids)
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
    run.scraped_count, run.new_count = result.scraped, len(result.posting_ids)
    run.duplicate_count, run.unfetched_count = result.duplicates, result.unfetched


def _scrape(
    session: Session,
    key: str,
    run: Run,
    result: RunResult,
    now: datetime,
    fetch_page: Callable[[str], str] | None,
) -> None:
    try:
        module = load_source(key)
        listings = module.fetch_jobs()
    except Exception as exc:  # noqa: BLE001 - recorded on the source
        log.exception("Source %r failed", key)
        result.ok, result.error = False, f"{type(exc).__name__}: {exc}"
        return

    links = list(dict.fromkeys(job["link"] for job in listings if job.get("link")))
    result.scraped = len(links)
    known = set(session.scalars(select(Posting.link).where(Posting.link.in_(links)))) if links else set()
    if known:
        session.execute(update(Posting).where(Posting.link.in_(known)).values(last_seen_at=now))
    result.duplicates += len(known)
    _count(run, result)
    session.commit()  # short write: never keep the lock while pages are fetched

    fetch_link = fetch_page or _module_fetcher(module) or fetch.fetch_page
    delay = _page_delay(module) if fetch_page is None else 0.0
    new_links = [link for link in links if link not in known]
    seen_offers: set[OfferKey] = set()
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
        if not html:  # usually transient: not stored, so the next run retries the link
            result.unfetched += 1
            continue
        page = parse_page(module, html)
        ckey = company_key(page.company) if page.error is None else None
        if ckey is not None and (title := normalize_title(page.title)):
            offer = (link_domain(link), title, ckey)
            if offer in seen_offers:
                log.info("Skipping duplicate offer %r: %s", offer, link)
                result.duplicates += 1
                continue
            seen_offers.add(offer)
        try:
            company = company_for(session, page.company) if ckey is not None else None
            posting = Posting(
                source_key=key,
                run_id=run.id,
                link=link,
                html=html or None,
                title=page.title or None,
                company_raw=page.company or None,
                company_key=company.key if company else None,
                description=page.description or None,
                salary=page.salary,
                work_mode=page.work_mode,
                parse_error=page.error,
                first_seen_at=now,
                last_seen_at=now,
            )
            session.add(posting)
            session.flush()
            _count(run, result)
            run.new_count += 1
            session.commit()
        except SQLAlchemyError:
            log.exception("Storing %s failed; it is retried on the next run", link)
            session.rollback()
            result.unfetched += 1
            continue
        result.posting_ids.append(posting.id)
