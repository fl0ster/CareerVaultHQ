"""Engine and sessions of the scraper's database (``SCRAPER_DB``): SQLite, or Postgres for
the managed service."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from functools import lru_cache

from sqlalchemy import Engine, create_engine, event, inspect, text, update
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from careervault_scraper.config import get_settings
from careervault_scraper.store import Base, Run

SCHEMA_LOCK = 0x5C4A9E00
"""Postgres advisory lock taken while the schema is created or updated: two Lambdas may
start at once."""

NEW_COLUMNS = {
    # Columns added after the first release: create_all doesn't add them to existing tables.
    ("runs", "unfetched_count"): "INTEGER NOT NULL DEFAULT 0",
    ("sources", "run_requested"): "BOOLEAN NOT NULL DEFAULT false",
}


def make_engine(url: str, *, null_pool: bool = False) -> Engine:
    pool = {"poolclass": NullPool} if null_pool else {}
    engine = create_engine(url, connect_args={"check_same_thread": False} if url.startswith("sqlite") else {}, **pool)
    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _pragmas(dbapi_connection, _record):  # pragma: no cover - trivial
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA busy_timeout=10000")
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return engine


@lru_cache
def get_engine() -> Engine:
    settings = get_settings()
    return make_engine(settings.db, null_pool=settings.db_null_pool)


@lru_cache
def session_factory() -> sessionmaker[Session]:
    return sessionmaker(get_engine(), expire_on_commit=False)


def init_db(engine: Engine | None = None, *, stale_after: timedelta | None = None) -> None:
    """Create the schema, add columns newer than an existing database, and fail the runs
    left ``running``. Without ``stale_after``, all of them: a restart interrupted them. With
    it (Lambda, where another function may be scraping right now), those started longer ago."""
    engine = engine or get_engine()
    with engine.begin() as conn:
        if conn.dialect.name == "postgresql":
            conn.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": SCHEMA_LOCK})
        Base.metadata.create_all(conn)
        inspector = inspect(conn)
        for (table, column), ddl in NEW_COLUMNS.items():
            if column not in {c["name"] for c in inspector.get_columns(table)}:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
        now = datetime.now(UTC)
        stale = update(Run).where(Run.status == "running")
        if stale_after is not None:
            stale = stale.where(Run.started_at < now - stale_after)
        conn.execute(stale.values(status="failed", error="interrupted (the scraper stopped mid-run)", finished_at=now))
