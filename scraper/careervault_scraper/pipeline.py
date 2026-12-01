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
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from types import ModuleType
from typing import Any
from urllib.parse import urlparse

from careervault_jobparse.text.salary import salary_from_text
from careervault_jobparse.text.work_mode import WORK_MODES, work_mode_from_text
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from careervault_scraper import fetch
from careervault_scraper.catalog import apply_run_result
from careervault_scraper.companies import company_for
from careervault_scraper.sources import load_source
from careervault_scraper.store import Posting, Run, Source

log = logging.getLogger(__name__)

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
    unfetched page is retried on the next run)."""
    hook = getattr(module, "fetch_page", None)
    if not callable(hook):
        return None

    def fetch_link(url: str) -> str:
        try:
            return hook(url) or ""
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
    """New links whose page could not be fetched (retried on the next run)."""
    posting_ids: list[int] = field(default_factory=list)


def run_source(session: Session, key: str, *, fetch_page: Callable[[str], str] | None = None) -> RunResult:
    """Scrape source ``key`` once and store its new postings. Never raises for a failing
    source: the failure is recorded on its row and in the result. Commits.

    Job pages come from ``fetch_page`` when given, else from the source's own
    ``fetch_page`` hook, else from ``careervault_scraper.fetch.fetch_page``."""
    source = session.get(Source, key)
    if source is None:
        raise ValueError(f"unknown source: {key!r}")
    run = Run(source_key=key)
    session.add(run)
    session.commit()
    result = RunResult(source=key, ok=True)
    now = datetime.now(UTC)

    try:
        module = load_source(key)
        listings = module.fetch_jobs()
    except Exception as exc:  # noqa: BLE001 - recorded on the source
        log.exception("Source %r failed", key)
        result.ok, result.error = False, f"{type(exc).__name__}: {exc}"
        listings, module = [], None

    links = list(dict.fromkeys(job["link"] for job in listings if job.get("link")))
    result.scraped = len(links)
    known = set(session.scalars(select(Posting.link).where(Posting.link.in_(links)))) if links else set()
    if known:
        session.execute(update(Posting).where(Posting.link.in_(known)).values(last_seen_at=now))
    result.duplicates += len(known)

    fetch_link = fetch_page or _module_fetcher(module) or fetch.fetch_page
    seen_offers: set[OfferKey] = set()
    for link in links:
        if link in known or module is None:
            continue
        html = fetch_link(link)
        if not html:  # usually transient: not stored, so the next run retries the link
            result.unfetched += 1
            continue
        page = parse_page(module, html)
        company = company_for(session, page.company) if page.error is None else None
        if company is not None and (title := normalize_title(page.title)):
            offer = (link_domain(link), title, company.key)
            if offer in seen_offers:
                log.info("Skipping duplicate offer %r: %s", offer, link)
                result.duplicates += 1
                continue
            seen_offers.add(offer)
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
        result.posting_ids.append(posting.id)
    result.new = len(result.posting_ids)

    apply_run_result(source, ok=result.ok, error=result.error, scraped=result.scraped, new=result.new, now=now)
    run.status = "finished" if result.ok else "failed"
    run.error = result.error
    run.scraped_count, run.new_count, run.duplicate_count = result.scraped, result.new, result.duplicates
    run.finished_at = datetime.now(UTC)
    session.commit()
    log.info("Source %s: %d listed, %d new, %d duplicates", key, result.scraped, result.new, result.duplicates)
    return result
