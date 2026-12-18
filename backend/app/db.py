"""SQLAlchemy engine / session shared by the API and the workers.

The schema is managed by Alembic (``app/migrations``): ``init_db()`` upgrades the database
to the latest revision at API, worker and scheduler startup. Every change to ``app.models``
needs a new revision (``alembic revision --autogenerate -m "..."`` from ``backend/``).
"""

from __future__ import annotations

import fcntl
import os
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

MIGRATIONS_DIR = Path(__file__).parent / "migrations"

_extra_version_locations: list[Path] = []


def add_version_location(path: Path) -> None:
    """Also run the Alembic revisions in ``path``: a separate branch whose first revision
    ``depends_on`` one of ours (a deployment's own tables). ``init_db`` upgrades every head."""
    if path not in _extra_version_locations:
        _extra_version_locations.append(path)


class Base(DeclarativeBase):
    pass


def make_engine(database_url: str) -> Engine:
    if database_url.startswith("sqlite"):
        connect_args = {"check_same_thread": False}
    elif database_url.startswith("postgresql"):
        connect_args = {"options": "-c timezone=UTC"}  # timestamps come back in UTC, as on SQLite
    else:
        connect_args = {}
    engine = create_engine(database_url, connect_args=connect_args)
    if database_url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _sqlite_pragmas(dbapi_connection, _record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.close()

    return engine


@lru_cache
def get_engine() -> Engine:
    return make_engine(get_settings().database_url)


def init_db(engine: Engine | None = None) -> None:
    """Bring the database up to the latest Alembic revision (creating it when empty).

    Run at API, worker and scheduler startup; the three may start together, so on SQLite
    the upgrade holds an exclusive lock on a file next to the database, on Postgres an
    advisory lock (released with the transaction)."""
    engine = engine or get_engine()
    with _migration_lock(engine), engine.connect() as connection:
        try:
            postgres = connection.dialect.name == "postgresql"
            if postgres:
                connection.exec_driver_sql("SELECT pg_advisory_xact_lock(4242)")
            config = alembic_config()
            config.attributes["connection"] = connection
            command.upgrade(config, "heads")
            connection.commit()
            if not postgres:
                # Planner statistics: without them SQLite may pick a tenant_id index (one value
                # for every row) over a selective one.
                connection.exec_driver_sql("PRAGMA analysis_limit=1000")
                connection.exec_driver_sql("ANALYZE")
                connection.commit()
        finally:
            # Migrations run with foreign keys off (see migrations/env.py), and SQLite ignores
            # turning them back on inside the transaction a migration leaves open: discard the
            # connection instead of returning it to the pool. The next one gets the pragmas
            # from make_engine's connect listener.
            connection.invalidate()


def alembic_config(*, extra: bool = True) -> Config:
    """Alembic configuration of the migrations shipped in ``app/migrations`` (plus any added
    with ``add_version_location``)."""
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    if extra and _extra_version_locations:
        config.set_main_option("path_separator", "os")
        locations = [MIGRATIONS_DIR / "versions", *_extra_version_locations]
        config.set_main_option("version_locations", os.pathsep.join(str(p) for p in locations))
    return config


@contextmanager
def _migration_lock(engine: Engine) -> Iterator[None]:
    database = engine.url.database if engine.dialect.name == "sqlite" else None
    if not database or database == ":memory:":
        yield
        return
    with open(f"{database}.migrate.lock", "w") as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_file, fcntl.LOCK_UN)


def session_factory(engine: Engine | None = None) -> sessionmaker[Session]:
    return sessionmaker(bind=engine or get_engine(), expire_on_commit=False)


def get_session() -> Iterator[Session]:
    """FastAPI dependency. Tests override this with a temporary SQLite database."""
    with session_factory()() as session:
        yield session
