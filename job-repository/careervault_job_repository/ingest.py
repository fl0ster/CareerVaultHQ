"""What the scraper pushes (``/v1/ingest``): source status, the links a listing showed and
raw job pages, which are parsed, deduplicated, given a company and stored as ``Posting``.

Dedupe: a link already stored is known (its ``last_seen_at`` is refreshed, which keeps it
from being pruned while it is still listed); so is the same offer under another link of the
same source (link domain + title + company key), which some boards publish once per location.
"""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime
from types import ModuleType
from typing import Any
from urllib.parse import urlparse

from careervault_jobparse.text.company import company_key
from careervault_jobsources import generic
from careervault_jobsources.parse import parse_page, role_category_of
from careervault_jobsources.sources import load_source
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from careervault_job_repository.companies import company_for
from careervault_job_repository.feed import prune
from careervault_job_repository.store import Posting, Source

log = logging.getLogger(__name__)


def normalize_title(title: str | None) -> str:
    """Title as compared for duplicates: whitespace collapsed, lowercased."""
    return re.sub(r"\s+", " ", title or "").strip().lower()


def link_domain(link: str) -> str:
    """Domain of ``link``, lowercased and without a leading ``www.``."""
    return urlparse(link).netloc.lower().removeprefix("www.")


def _module(key: str) -> ModuleType:
    """The source's module, or the generic parser when this repository does not have it."""
    try:
        return load_source(key)
    except Exception:  # noqa: BLE001 - unknown or broken here (e.g. a scraper-only drop-in)
        return generic


def _source(session: Session, key: str) -> Source:
    row = session.get(Source, key)
    if row is None:  # a posting before the scraper reported the source
        row = Source(key=key, name=key, consecutive_failures=0, enabled=True)
        session.add(row)
        session.flush()
    return row


def upsert_source(session: Session, key: str, status: dict[str, Any]) -> Source:
    """Store the scraper's view of source ``key``. Commits."""
    row = _source(session, key)
    for name, value in status.items():
        setattr(row, name, value)
    session.commit()
    return row


def seen(session: Session, key: str, links: list[str], retention_days: int) -> list[str]:
    """The links of a listing that are not stored yet; the stored ones are marked seen now.
    Prunes postings past retention too (once per scrape is often enough). Commits."""
    links = list(dict.fromkeys(links))
    known = set(session.scalars(select(Posting.link).where(Posting.link.in_(links)))) if links else set()
    if known:
        session.execute(update(Posting).where(Posting.link.in_(known)).values(last_seen_at=datetime.now(UTC)))
    session.commit()
    if pruned := prune(session, retention_days):
        log.info("Pruned %d postings older than %d days", pruned, retention_days)
    return [link for link in links if link not in known]


def ingest_posting(session: Session, key: str, link: str, html: str) -> tuple[str, int | None]:
    """Parse and store one raw job page: ``("new" | "known" | "duplicate", posting id)``.
    The source's own module parses it when this repository has it, else the generic parser.
    A page that cannot be parsed is stored with ``parse_error`` (so it is not pushed again)
    but never served. Commits."""
    existing_id = session.scalar(select(Posting.id).where(Posting.link == link))
    if existing_id is not None:
        session.execute(update(Posting).where(Posting.id == existing_id).values(last_seen_at=datetime.now(UTC)))
        session.commit()
        return "known", existing_id
    page = parse_page(_module(key), html)
    ckey = company_key(page.company) if page.error is None else None
    title = normalize_title(page.title)
    if ckey is not None and title:
        same_company = session.execute(
            select(Posting.link, Posting.title).where(Posting.source_key == key, Posting.company_key == ckey)
        )
        if any(link_domain(other) == link_domain(link) and normalize_title(t) == title for other, t in same_company):
            log.info("Skipping duplicate offer %r: %s", (title, ckey), link)
            return "duplicate", None
    _source(session, key)
    company = company_for(session, page.company) if ckey is not None else None
    now = datetime.now(UTC)
    posting = Posting(
        source_key=key,
        link=link,
        html=html,
        title=page.title or None,
        company_raw=page.company or None,
        company_key=company.key if company else None,
        description=page.description or None,
        salary=page.salary,
        work_mode=page.work_mode,
        role_category=page.role_category,
        role_category_raw=page.role_category_raw or None,
        parse_error=page.error,
        first_seen_at=now,
        last_seen_at=now,
    )
    session.add(posting)
    session.commit()
    return "new", posting.id


def backfill_role_categories(session: Session, batch: int = 200) -> int:
    """Give every parsed posting without one its role category, from the stored page (the
    source's ``parse_board_category`` hook, else the title). Postings stored before role
    categories existed need it once; afterwards there is nothing left to do. Commits."""
    modules: dict[str, ModuleType] = {}
    done = 0
    pending = (
        select(Posting.id, Posting.source_key, Posting.html, Posting.title)
        .where(Posting.role_category.is_(None), Posting.parse_error.is_(None))
        .limit(batch)
    )
    # role_category_for never answers None, so each batch leaves the pending set.
    while rows := session.execute(pending).all():
        for posting_id, key, html, title in rows:
            if key not in modules:
                modules[key] = _module(key)
            category, raw = role_category_of(modules[key], html or "", title)
            session.execute(
                update(Posting).where(Posting.id == posting_id).values(role_category=category, role_category_raw=raw or None)
            )
        session.commit()
        done += len(rows)
    return done
