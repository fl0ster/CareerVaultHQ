"""Reading the feed (postings and companies by cursor) and pruning it."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, selectinload

from careervault_scraper.store import Company, CompanyChange, Posting, State


def pruned_through(session: Session) -> int:
    value = session.get(State, State.PRUNED_THROUGH)
    return int(value.value) if value is not None else 0


@dataclass(frozen=True)
class PostingPage:
    items: list[Posting]
    next_cursor: int
    truncated: bool
    """``after`` is older than postings that were pruned: the client missed some."""


def postings_page(session: Session, *, after: int, limit: int, sources: list[str] | None = None) -> PostingPage:
    """Parsed postings with ``id > after`` (oldest first). ``next_cursor`` is the last id
    returned (or ``after`` when nothing is new), so passing it back resumes the feed."""
    query = (
        select(Posting)
        .where(Posting.id > after, Posting.parse_error.is_(None))
        .options(selectinload(Posting.company).selectinload(Company.aliases))
        .order_by(Posting.id)
        .limit(limit)
    )
    if sources:
        query = query.where(Posting.source_key.in_(sources))
    items = list(session.scalars(query))
    next_cursor = items[-1].id if items else after
    if not items and not sources:
        # Skip over unparseable postings so an idle cursor still advances.
        next_cursor = max(after, session.scalar(select(func.max(Posting.id))) or 0)
    return PostingPage(items, next_cursor, truncated=after < pruned_through(session))


@dataclass(frozen=True)
class CompanyPage:
    items: list[Company]
    next_cursor: int


def companies_page(session: Session, *, after: int, limit: int) -> CompanyPage:
    """Companies created or given a new alias since change ``after``."""
    latest = func.max(CompanyChange.seq).label("seq")
    rows = session.execute(
        select(CompanyChange.company_id, latest)
        .where(CompanyChange.seq > after)
        .group_by(CompanyChange.company_id)
        .order_by(latest)
        .limit(limit)
    ).all()
    if not rows:
        return CompanyPage([], after)
    by_id = {
        c.id: c
        for c in session.scalars(
            select(Company).where(Company.id.in_([r[0] for r in rows])).options(selectinload(Company.aliases))
        )
    }
    return CompanyPage([by_id[r[0]] for r in rows if r[0] in by_id], rows[-1][1])


def prune(session: Session, retention_days: int, now: datetime | None = None) -> int:
    """Delete postings not seen in any listing for ``retention_days`` and remember the
    highest pruned id (for ``truncated``). Returns the number deleted. Commits."""
    cutoff = (now or datetime.now(UTC)) - timedelta(days=retention_days)
    old = select(Posting.id).where(Posting.last_seen_at < cutoff)
    highest = session.scalar(select(func.max(old.subquery().c.id)))
    if highest is None:
        return 0
    deleted = session.execute(delete(Posting).where(Posting.last_seen_at < cutoff)).rowcount
    state = session.get(State, State.PRUNED_THROUGH)
    if state is None:
        session.add(State(key=State.PRUNED_THROUGH, value=str(highest)))
    elif int(state.value) < highest:
        state.value = str(highest)
    session.commit()
    return deleted or 0
