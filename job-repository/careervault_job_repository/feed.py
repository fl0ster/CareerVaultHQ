"""Reading the feed (postings by cursor) and pruning it."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from threading import Event

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, selectinload, sessionmaker

from careervault_job_repository.store import Posting, PostingHtml, State

log = logging.getLogger(__name__)


def pruned_through(session: Session) -> int:
    value = session.get(State, State.PRUNED_THROUGH)
    return int(value.value) if value is not None else 0


@dataclass(frozen=True)
class PostingPage:
    items: list[Posting]
    next_cursor: int
    truncated: bool
    """``after`` is older than postings that were pruned: the client missed some."""


def postings_page(
    session: Session,
    *,
    after: int,
    limit: int,
    sources: list[str] | None = None,
    categories: list[str] | None = None,
    include_html: bool = False,
) -> PostingPage:
    """Parsed postings with ``id > after`` (oldest first), optionally only of some sources
    and/or role categories. ``next_cursor`` is the last id returned (or ``after`` when
    nothing is new), so passing it back resumes the feed. The raw pages are loaded only with
    ``include_html``."""
    query = (
        select(Posting)
        .where(Posting.id > after, Posting.parse_error.is_(None))
        .options(selectinload(Posting.company))
        .order_by(Posting.id)
        .limit(limit)
    )
    if include_html:
        query = query.options(selectinload(Posting.page))
    if sources:
        query = query.where(Posting.source_key.in_(sources))
    if categories:
        query = query.where(Posting.role_category.in_(categories))
    items = list(session.scalars(query))
    next_cursor = items[-1].id if items else after
    if not items and not sources and not categories:
        # Skip over unparseable postings so an idle cursor still advances.
        next_cursor = max(after, session.scalar(select(func.max(Posting.id))) or 0)
    return PostingPage(items, next_cursor, truncated=after < pruned_through(session))


def category_counts(session: Session) -> dict[str, int]:
    """Served (parsed) postings per role category."""
    rows = session.execute(
        select(Posting.role_category, func.count())
        .where(Posting.parse_error.is_(None), Posting.role_category.is_not(None))
        .group_by(Posting.role_category)
    )
    return dict(rows.all())


PRUNE_BATCH = 500
"""Postings deleted per transaction: each holds the write lock only briefly, so ingest
and the feed keep answering while a large backlog (full HTML pages, on an SD card) goes."""
PRUNE_INTERVAL = 3600.0
"""Seconds between the background pruner's passes (the first runs at start)."""


def prune(session: Session, retention_days: int, now: datetime | None = None, batch: int = PRUNE_BATCH) -> int:
    """Delete postings not seen in any listing for ``retention_days``, ``batch`` at a time
    (one commit each), and remember the highest pruned id (for ``truncated``). Returns the
    number deleted."""
    cutoff = (now or datetime.now(UTC)) - timedelta(days=retention_days)
    deleted = 0
    while ids := list(
        session.scalars(select(Posting.id).where(Posting.last_seen_at < cutoff).order_by(Posting.id).limit(batch))
    ):
        session.execute(delete(PostingHtml).where(PostingHtml.posting_id.in_(ids)))
        session.execute(delete(Posting).where(Posting.id.in_(ids)))
        state = session.get(State, State.PRUNED_THROUGH)
        if state is None:
            session.add(State(key=State.PRUNED_THROUGH, value=str(ids[-1])))
        elif int(state.value) < ids[-1]:
            state.value = str(ids[-1])
        session.commit()
        deleted += len(ids)
    return deleted


def run_pruner(sessions: sessionmaker[Session], retention_days: int, stop: Event, interval: float = PRUNE_INTERVAL) -> None:
    """Prune now, then every ``interval`` seconds until ``stop`` is set (a background thread
    of the API, so no request waits on it)."""
    while True:
        try:
            with sessions() as session:
                if pruned := prune(session, retention_days):
                    log.info("Pruned %d postings older than %d days", pruned, retention_days)
        except Exception:
            log.exception("Pruning failed")
        if stop.wait(interval):
            return
