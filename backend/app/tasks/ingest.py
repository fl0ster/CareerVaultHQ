"""Pulling the job feed (the scraper service) into the app, as background (RQ) jobs.

``ingest_postings`` is one feed sync:

1. If ``Settings.scraper_url`` changed since the last sync (e.g. bundled -> managed), every
   cursor and feed id belongs to the old scraper: they are reset, so the new feed is read
   from its start and companies are re-linked by name (``app.services.companies``).
2. The source list is mirrored (``sync_sources``) and the companies feed is applied to the
   company mirror.
3. For every subscribed source (enabled, offered by the feed) its postings are paged from
   that source's cursor, oldest first. Each posting whose link is new becomes a ``Job`` and
   a ``JobParseResult`` (already parsed, company resolved, enrichment included when the
   scraper has it); the page and the advanced cursor are committed together.
4. The new jobs are queued for evaluation **newest first**: after a long absence the
   freshest postings get scored before the backlog.

A ``ScrapeRun`` row records the sync, and the jobs reference it (``app.services.cleanup``
dates jobs by it). ``scrape(source)`` (``POST /api/scrape``) asks the scraper to scrape now,
waits for the run to finish and then syncs.
"""

from __future__ import annotations

import logging
import time
from datetime import UTC, datetime
from typing import Any

from rq import get_current_job
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import init_db, session_factory
from app.integrations.scraper import ScraperClient, ScraperError
from app.integrations.scraper.models import Posting
from app.models import Company, FeedState, Job, JobParseResult, ScrapeRun, ScrapeSource
from app.services.companies import mirror_company
from app.services.sources import get_source, subscribed_sources, sync_sources

log = logging.getLogger(__name__)

RUN_WAIT_SECONDS = 540
"""How long ``scrape`` waits for the scraper's runs to finish (below its RQ timeout)."""
RUN_POLL_SECONDS = 3.0


def _state(session: Session, stream: str) -> FeedState:
    state = session.get(FeedState, stream)
    if state is None:
        state = FeedState(stream=stream, cursor=0)
        session.add(state)
    return state


def check_origin(session: Session, scraper_url: str) -> bool:
    """Remember ``scraper_url`` as the feed's origin; when it differs from the stored one,
    reset every cursor and feed id (they belong to the previous scraper). Returns whether
    a reset happened. Not committed."""
    origin = _state(session, FeedState.ORIGIN)
    reset = origin.value is not None and origin.value != scraper_url
    if reset:
        log.warning("Job feed moved from %s to %s: resetting cursors and feed ids", origin.value, scraper_url)
        session.execute(update(FeedState).where(FeedState.stream != FeedState.ORIGIN).values(cursor=0, truncated_at=None))
        session.execute(update(Company).values(feed_id=None))
        session.execute(update(JobParseResult).values(feed_posting_id=None))
    origin.value = scraper_url
    return reset


def sync_companies(session: Session, client: ScraperClient, sources: dict[str, ScrapeSource]) -> int:
    """Apply the companies feed to the mirror; returns how many companies changed."""
    state = _state(session, FeedState.COMPANIES)
    changed = 0
    while True:
        page = client.companies(after=state.cursor)
        for company in page.items:
            mirror_company(session, company, sources)
        changed += len(page.items)
        state.cursor = page.next_cursor
        state.last_sync_at = datetime.now(UTC)
        session.commit()
        if not page.items:
            return changed


def _store(session: Session, posting: Posting, source: ScrapeSource, run: ScrapeRun, sources) -> JobParseResult:
    # Mirror the company first: its lookups autoflush, which must not meet a half-built job.
    company = mirror_company(session, posting.company, sources) if posting.company else None
    job = Job(link=posting.link, source=source, html=posting.html, scrape_run=run)
    enrichment = posting.enrichment
    result = JobParseResult(
        job=job,
        feed_posting_id=posting.id,
        title=(posting.title or "")[:512] or None,
        company=company,
        description=posting.description,
        salary=posting.salary,
        work_mode=posting.work_mode,
        technologies=enrichment.technologies if enrichment else None,
        interview_steps=enrichment.interview_steps if enrichment else None,
    )
    session.add_all([job, result])
    return result


def ingest_source(
    session: Session,
    client: ScraperClient,
    source: ScrapeSource,
    run: ScrapeRun,
    settings: Settings,
    sources: dict[str, ScrapeSource],
) -> tuple[list[tuple[datetime, JobParseResult]], int, int]:
    """Page one source's postings from its cursor. Returns ``(new results with their
    first-seen time, postings read, duplicates)``. Commits per page."""
    state = _state(session, FeedState.postings(source.key))
    new: list[tuple[datetime, JobParseResult]] = []
    read = duplicates = 0
    while True:
        page = client.postings(
            after=state.cursor,
            limit=settings.feed_page_size,
            sources=[source.key],
            include_html=settings.feed_include_html,
        )
        links = [p.link for p in page.items]
        known = set(session.scalars(select(Job.link).where(Job.link.in_(links)))) if links else set()
        for posting in page.items:
            read += 1
            if posting.link in known:
                duplicates += 1
                continue
            known.add(posting.link)
            new.append((posting.first_seen_at, _store(session, posting, source, run, sources)))
        now = datetime.now(UTC)
        if page.truncated:
            state.truncated_at = now
        state.cursor = page.next_cursor
        state.last_sync_at = now
        session.commit()
        if len(page.items) < settings.feed_page_size:
            return new, read, duplicates


def _enqueue_newest_first(new: list[tuple[datetime, JobParseResult]]) -> list[str]:
    """Queue each new job's evaluation at the front of the queue, oldest first, so the
    newest ends up in front."""
    from app.tasks.parse.parse import enqueue_evaluation  # parse imports the evaluate task

    ids = []
    for _, result in sorted(new, key=lambda item: item[0]):
        if (rq_id := enqueue_evaluation(result)) is not None:
            ids.append(rq_id)
    return ids


def _current_rq_job_id() -> str | None:
    job = get_current_job()
    return job.id if job is not None else None


def ingest_postings(client: ScraperClient | None = None) -> dict[str, Any]:
    """One feed sync (see the module docstring). Returns::

        {
            "scrape_run_id": <id of the ScrapeRun row>,
            "sources": {"<key>": {"read": .., "new": .., "duplicates": ..}, ...},
            "count": <postings read>, "new": <jobs created>, "duplicates": <links already known>,
            "companies": <companies updated>, "reset": <the feed origin changed>,
            "evaluate_jobs": [<RQ job ids>],
        }

    A scraper failure is recorded on the ``origin`` feed state (shown in the UI) and
    re-raised, so the RQ job fails too.
    """
    init_db()
    settings = get_settings()
    client = client or ScraperClient(settings)
    with session_factory()() as session:
        reset = check_origin(session, settings.scraper_url)
        origin = _state(session, FeedState.ORIGIN)
        run = ScrapeRun(rq_job_id=_current_rq_job_id())
        session.add(run)
        session.commit()
        summary: dict[str, Any] = {"scrape_run_id": run.id, "sources": {}, "reset": reset}
        new: list[tuple[datetime, JobParseResult]] = []
        read = duplicates = 0
        try:
            rows = sync_sources(session, client.sources())
            by_key = {row.key: row for row in rows}
            summary["companies"] = sync_companies(session, client, by_key)
            for source in subscribed_sources(session):
                source_new, source_read, source_duplicates = ingest_source(session, client, source, run, settings, by_key)
                summary["sources"][source.key] = {
                    "read": source_read,
                    "new": len(source_new),
                    "duplicates": source_duplicates,
                }
                new += source_new
                read += source_read
                duplicates += source_duplicates
        except ScraperError as exc:
            session.rollback()
            origin.last_error = str(exc)
            run.status, run.error = "failed", str(exc)
            run.finished_at = datetime.now(UTC)
            session.commit()
            raise
        origin.last_error = None
        origin.last_sync_at = datetime.now(UTC)
        run.status = "finished"
        run.scraped_count, run.new_count, run.duplicate_count = read, len(new), duplicates
        run.finished_at = datetime.now(UTC)
        session.commit()
        summary.update(count=read, new=len(new), duplicates=duplicates, evaluate_jobs=_enqueue_newest_first(new))
        log.info("Feed sync %d: %d read, %d new, %d duplicates", run.id, read, len(new), duplicates)
        return summary


def scrape(source: str | None = None, client: ScraperClient | None = None) -> dict[str, Any]:
    """``POST /api/scrape``: ask the scraper to scrape ``source`` (or every subscribed
    source) now, wait until those runs finished, then sync the feed. When the scraper does
    not offer "run now" (a managed service may not) this is just a sync."""
    init_db()
    settings = get_settings()
    client = client or ScraperClient(settings)
    if client.meta().capabilities.run_now:
        with session_factory()() as session:
            sync_sources(session, client.sources())
            if source is not None:
                row = get_source(session, source)
                if row is None or row.module_error is not None:
                    raise ValueError(f"source {source!r} is not available")
                keys = [source]
            else:
                keys = [row.key for row in subscribed_sources(session) if row.module_error is None]
        before = {s.key: s.last_run_at for s in client.sources()}
        for key in keys:
            client.run(key)
        deadline = time.monotonic() + RUN_WAIT_SECONDS
        pending = set(keys)
        while pending and time.monotonic() < deadline:
            time.sleep(RUN_POLL_SECONDS)
            now = {s.key: s.last_run_at for s in client.sources()}
            pending = {key for key in pending if now.get(key) == before.get(key)}
        if pending:
            log.warning("Scraper runs of %s did not finish in time; syncing what is there", sorted(pending))
    return ingest_postings(client)
