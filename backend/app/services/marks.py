"""Keys that expire, in the database: the managed service's throttles and rate limits.

The serverless deployment has no Redis, so ``marks`` stands in for ``SET NX EX``, ``TTL`` and
``INCR``. Each call is one atomic statement, run and committed in a session of its own, so a
mark never waits for (or rolls back with) the request's transaction.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from sqlalchemy import case, delete, select, update
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session

from app.db import session_factory
from app.models import Mark

PURGE_AFTER = timedelta(hours=1)
"""Expired marks older than this are deleted by ``purge``."""


def _now(now: datetime | None) -> datetime:
    return (now or datetime.now(UTC)).astimezone(UTC)


def _insert(session: Session):
    return (postgresql if session.get_bind().dialect.name == "postgresql" else sqlite).insert(Mark.__table__)


def claim(key: str, seconds: float, now: datetime | None = None) -> bool:
    """Set ``key`` for ``seconds`` unless it is set already (``SET NX EX``): whether it was."""
    now = _now(now)
    table = Mark.__table__
    with session_factory()() as session:
        stmt = _insert(session).values(key=key, expires_at=now + timedelta(seconds=max(1, seconds)), count=1)
        stmt = stmt.on_conflict_do_update(
            index_elements=["key"],
            set_={"expires_at": stmt.excluded.expires_at, "count": 1},
            where=table.c.expires_at <= now,
        ).returning(table.c.key)
        claimed = session.execute(stmt).first() is not None
        session.commit()
    return claimed


def extend(key: str, seconds: float, now: datetime | None = None) -> None:
    """Move ``key``'s expiry to ``seconds`` from now (``EXPIRE``), if it is set."""
    now = _now(now)
    with session_factory()() as session:
        session.execute(
            update(Mark)
            .where(Mark.key == key, Mark.expires_at > now)
            .values(expires_at=now + timedelta(seconds=max(1, seconds)))
        )
        session.commit()


def hit(key: str, seconds: float, now: datetime | None = None) -> int:
    """Count one more hit on ``key``, which expires ``seconds`` after its first (``INCR`` +
    ``EXPIRE`` on a fresh key): the count so far."""
    now = _now(now)
    table = Mark.__table__
    with session_factory()() as session:
        stmt = _insert(session).values(key=key, expires_at=now + timedelta(seconds=max(1, seconds)), count=1)
        expired = table.c.expires_at <= now
        stmt = stmt.on_conflict_do_update(
            index_elements=["key"],
            set_={
                "count": case((expired, 1), else_=table.c.count + 1),
                "expires_at": case((expired, stmt.excluded.expires_at), else_=table.c.expires_at),
            },
        ).returning(table.c.count)
        count = session.execute(stmt).scalar_one()
        session.commit()
    return count


def ttl(key: str, now: datetime | None = None) -> int | None:
    """Whole seconds until ``key`` expires; ``None`` when it isn't set."""
    now = _now(now)
    with session_factory()() as session:
        expires_at = session.scalar(select(Mark.expires_at).where(Mark.key == key))
    if expires_at is None:
        return None
    if expires_at.tzinfo is None:  # SQLite drops it; stored in UTC
        expires_at = expires_at.replace(tzinfo=UTC)
    left = int((expires_at - now).total_seconds())
    return left if left > 0 else None


def purge(now: datetime | None = None) -> int:
    """Delete the marks that expired over ``PURGE_AFTER`` ago; how many."""
    now = _now(now)
    with session_factory()() as session:
        deleted = session.execute(delete(Mark).where(Mark.expires_at < now - PURGE_AFTER)).rowcount
        session.commit()
    return deleted or 0
