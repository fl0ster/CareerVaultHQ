"""Reading the feed (postings by cursor) and pruning it."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, selectinload

from careervault_job_repository.store import Posting, State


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
) -> PostingPage:
    """Parsed postings with ``id > after`` (oldest first), optionally only of some sources
    and/or role categories. ``next_cursor`` is the last id returned (or ``after`` when
    nothing is new), so passing it back resumes the feed."""
    query = (
        select(Posting)
        .where(Posting.id > after, Posting.parse_error.is_(None))
        .options(selectinload(Posting.company))
        .order_by(Posting.id)
        .limit(limit)
    )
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
