"""Engine and sessions of the scraper's database (``SCRAPER_DB``)."""

from __future__ import annotations

from datetime import UTC, datetime
from functools import lru_cache

from sqlalchemy import Engine, create_engine, event, inspect, text, update
from sqlalchemy.orm import Session, sessionmaker

from careervault_scraper.config import get_settings
from careervault_scraper.store import Base, Run


def make_engine(url: str) -> Engine:
    engine = create_engine(url, connect_args={"check_same_thread": False} if url.startswith("sqlite") else {})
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
    return make_engine(get_settings().db)


@lru_cache
def session_factory() -> sessionmaker[Session]:
    return sessionmaker(get_engine(), expire_on_commit=False)


def init_db(engine: Engine | None = None) -> None:
    """Create the schema, add columns newer than an existing database, and fail the runs a
    restart interrupted (they would otherwise stay ``running`` forever)."""
    engine = engine or get_engine()
    Base.metadata.create_all(engine)
    columns = {column["name"] for column in inspect(engine).get_columns("runs")}
    with engine.begin() as conn:
        if "unfetched_count" not in columns:
            conn.execute(text("ALTER TABLE runs ADD COLUMN unfetched_count INTEGER NOT NULL DEFAULT 0"))
        conn.execute(
            update(Run)
            .where(Run.status == "running")
            .values(status="failed", error="interrupted (the scraper restarted)", finished_at=datetime.now(UTC))
        )
