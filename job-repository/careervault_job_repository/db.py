"""Engine and sessions of the repository's database (``JOB_REPOSITORY_DB``)."""

from __future__ import annotations

import logging
from functools import lru_cache

from careervault_jobparse.text.role_category import OTHER
from sqlalchemy import Engine, create_engine, event, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from careervault_job_repository.config import get_settings
from careervault_job_repository.store import Base

log = logging.getLogger(__name__)

ADDED_COLUMNS = {"postings": {"role_category": "VARCHAR(32)", "role_category_raw": "TEXT"}}
"""Columns added to tables after they were first created. ``create_all`` creates missing
tables only, so a database from before the column gets it here (nullable, no data lost)."""
ADDED_INDEXES = {
    "ix_postings_role_category": ("postings", ("role_category",)),
    "ix_postings_source_company": ("postings", ("source_key", "company_key")),
}
"""Indexes added after the tables were first created: ``name -> (table, columns)``."""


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


def _add_missing_columns(engine: Engine) -> None:
    with engine.begin() as conn:
        tables = inspect(conn)
        for table, columns in ADDED_COLUMNS.items():
            present = {column["name"] for column in tables.get_columns(table)}
            for name, ddl in columns.items():
                if name not in present:
                    log.info("Adding column %s.%s", table, name)
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
        present = {index["name"] for table in {t for t, _ in ADDED_INDEXES.values()} for index in tables.get_indexes(table)}
        for index, (table, columns) in ADDED_INDEXES.items():
            if index not in present:
                log.info("Creating index %s (one table scan; may take a while on a large database)", index)
                conn.execute(text(f"CREATE INDEX IF NOT EXISTS {index} ON {table} ({', '.join(columns)})"))


def init_db(engine: Engine | None = None) -> None:
    """Create the schema and add columns that newer versions brought (``ADDED_COLUMNS``). A
    database from before the split (the scraper's) is used as is: its ``runs`` table and
    ``postings.run_id`` column are simply ignored. Parsed postings stored before role
    categories existed get ``"other"`` in one UPDATE: re-parsing every stored page on start
    takes too long and too much memory on a Raspberry Pi."""
    engine = engine or get_engine()
    Base.metadata.create_all(engine)
    _add_missing_columns(engine)
    with engine.begin() as conn:
        done = conn.execute(
            text("UPDATE postings SET role_category = :other WHERE role_category IS NULL AND parse_error IS NULL"),
            {"other": OTHER},
        ).rowcount
    if done:
        log.info("Gave %d stored postings the role category %r", done, OTHER)
