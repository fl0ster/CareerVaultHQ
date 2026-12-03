"""SQLAlchemy engine / session shared by the API and the workers.

The schema is created with ``init_db()`` (``Base.metadata.create_all``) at API and
worker startup; there is no Alembic migration history yet. ``create_all`` never alters an
existing table, so ``init_db`` also adds the columns listed in ``ADDED_COLUMNS`` to
tables created before those columns existed, drops the ones in ``DROPPED_COLUMNS`` (rebuilding
the table when SQLite cannot drop one in place) and then the tables in ``DROPPED_TABLES``.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine, event, inspect
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

log = logging.getLogger(__name__)


class Base(DeclarativeBase):
    pass


def make_engine(database_url: str) -> Engine:
    connect_args = {"check_same_thread": False} if database_url.startswith("sqlite") else {}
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
    """Create all tables that do not exist yet."""
    import app.models  # noqa: F401 - register the models on Base.metadata

    engine = engine or get_engine()
    Base.metadata.create_all(engine)
    _execute(engine, _missing_columns(engine))
    for table in _tables_to_rebuild(engine):
        _rebuild_table(engine, table)
    _execute(engine, _obsolete_columns(engine))
    # After the columns: a foreign key column must not outlive the table it references.
    dropped_tables = _obsolete_tables(engine)
    _execute(engine, dropped_tables)
    if dropped_tables:
        _vacuum(engine)


ADDED_COLUMNS: dict[str, dict[str, str]] = {
    "applications": {
        "start_date": "DATE",
        "salary_override": "JSON",
        "work_mode_override": "VARCHAR(16)",
        "cv_overrides": "JSON",
        "career_growth": "JSON",
    },
    "generated_cvs": {
        "overrides": "JSON",
        "base_cv_id": "INTEGER REFERENCES generated_cvs(id)",
    },
    "work_history": {
        "application_id": "INTEGER REFERENCES applications(id) ON DELETE SET NULL",
        "prefill_state": "VARCHAR(16)",
        "kind": "VARCHAR(16) NOT NULL DEFAULT 'job'",
        "transition": "VARCHAR(16)",
        "journal_context": "TEXT",
        "journal_tech": "JSON",
        "journal_hash": "VARCHAR(64)",
        "journal_failed_hash": "VARCHAR(64)",
        "journal_warnings": "JSON",
        "journal_failed_months": "JSON",
        "exclude_from_cv": "BOOLEAN NOT NULL DEFAULT 0",
    },
    "application_events": {
        "source": "VARCHAR(16) NOT NULL DEFAULT 'manual'",
        "source_ref": "VARCHAR(128)",
        "stage_entry": "BOOLEAN NOT NULL DEFAULT 0",
    },
    "job_parse_results": {
        "interview_steps": "JSON",
        "technologies": "JSON",
        "salary": "JSON",
        "work_mode": "VARCHAR(16)",
    },
    "candidate_details": {
        "photo": "TEXT NOT NULL DEFAULT ''",
        "country": "VARCHAR(128) NOT NULL DEFAULT ''",
    },
    "job_evaluations": {
        "explanation": "TEXT",
        "model": "VARCHAR(128)",
        "location_probability": "FLOAT",
    },
    "gmail_monitor_settings": {
        "interview_label": "VARCHAR(128) NOT NULL DEFAULT 'interview-steps-registered'",
    },
}
"""Columns added to tables after they were first created: ``create_all`` only creates
missing tables, so these are added to existing databases with ``ALTER TABLE``."""


def _missing_columns(engine: Engine) -> list[str]:
    inspector = inspect(engine)
    statements = []
    for table, columns in ADDED_COLUMNS.items():
        existing = {column["name"] for column in inspector.get_columns(table)}
        statements += [
            f"ALTER TABLE {table} ADD COLUMN {name} {ddl}" for name, ddl in columns.items() if name not in existing
        ]
    return statements


DROPPED_COLUMNS: dict[str, list[str]] = {
    "candidate_details": ["education", "certifications", "consent_text"],
    "gmail_monitor_settings": ["email"],
    "job_evaluations": ["openrouter_call_id"],
}
"""Columns no longer in the models; dropped from existing databases with ``ALTER TABLE``,
after the indexes on them (SQLite refuses to drop an indexed column).
Education and certifications moved to ``work_history`` (``kind``); the Gmail monitor uses
the e-mail of the personal details; the consent clause is in ``cv_settings``; job
evaluations keep their ``model`` instead of a link to the dropped ``openrouter_calls``."""


def _tables_to_rebuild(engine: Engine) -> list[str]:
    """Tables with an obsolete column in a table-level ``FOREIGN KEY`` clause: SQLite refuses
    ``ALTER TABLE ... DROP COLUMN`` on those ("unknown column ... in foreign key definition")."""
    inspector = inspect(engine)
    tables = []
    for table, columns in DROPPED_COLUMNS.items():
        if not inspector.has_table(table):
            continue
        existing = {column["name"] for column in inspector.get_columns(table)}
        in_foreign_keys = {c for fk in inspector.get_foreign_keys(table) for c in fk["constrained_columns"]}
        if existing & in_foreign_keys & set(columns):
            tables.append(table)
    return tables


def _rebuild_table(engine: Engine, name: str) -> None:
    """Recreate ``name`` from its model and copy the rows of the columns the model still has
    (SQLite's documented procedure for schema changes ``ALTER TABLE`` cannot do). Foreign key
    enforcement is off meanwhile, so the rows of tables referencing this one are kept."""
    table = Base.metadata.tables[name]
    # In the same metadata, so the copy's foreign keys resolve; removed again in ``finally``.
    staging = table.to_metadata(Base.metadata, name=f"{name}__rebuild")
    staging.indexes.clear()  # the old table's indexes still hold the names until it is dropped
    existing = {column["name"] for column in inspect(engine).get_columns(name)}
    kept = ", ".join(c.name for c in table.columns if c.name in existing)
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
        try:
            conn.exec_driver_sql("BEGIN")
            try:
                staging.create(conn)
                conn.exec_driver_sql(f"INSERT INTO {staging.name} ({kept}) SELECT {kept} FROM {name}")
                conn.exec_driver_sql(f"DROP TABLE {name}")
                conn.exec_driver_sql(f"ALTER TABLE {staging.name} RENAME TO {name}")
                for index in table.indexes:
                    index.create(conn)
                conn.exec_driver_sql("COMMIT")
            except Exception:
                conn.exec_driver_sql("ROLLBACK")
                raise
        finally:
            conn.exec_driver_sql("PRAGMA foreign_keys=ON")
            Base.metadata.remove(staging)


def _obsolete_columns(engine: Engine) -> list[str]:
    inspector = inspect(engine)
    statements = []
    for table, columns in DROPPED_COLUMNS.items():
        if not inspector.has_table(table):
            continue
        existing = {column["name"] for column in inspector.get_columns(table)}
        dropped = {name for name in columns if name in existing}
        statements += [
            f"DROP INDEX IF EXISTS {index['name']}"
            for index in inspector.get_indexes(table)
            if index["name"] and dropped & set(index["column_names"])
        ]
        statements += [f"ALTER TABLE {table} DROP COLUMN {name}" for name in columns if name in dropped]
    return statements


DROPPED_TABLES: list[str] = ["openrouter_calls"]
"""Tables no longer in the models; dropped from existing databases together with their data.
``openrouter_calls`` (one row per OpenRouter call, with its prompt and response) was replaced
by the hourly totals in ``openrouter_usage``."""


def _obsolete_tables(engine: Engine) -> list[str]:
    inspector = inspect(engine)
    return [f"DROP TABLE IF EXISTS {table}" for table in DROPPED_TABLES if inspector.has_table(table)]


def _vacuum(engine: Engine) -> None:
    """Give the space of dropped tables back to the file system (SQLite only). Best effort:
    if another process holds the database, the space is only reused by later writes."""
    if engine.dialect.name != "sqlite":
        return
    try:
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            conn.exec_driver_sql("VACUUM")
    except OperationalError as exc:
        log.warning("VACUUM after dropping obsolete tables failed: %s", exc)


def _execute(engine: Engine, statements: list[str]) -> None:
    if statements:
        with engine.begin() as conn:
            for statement in statements:
                conn.exec_driver_sql(statement)


def session_factory(engine: Engine | None = None) -> sessionmaker[Session]:
    return sessionmaker(bind=engine or get_engine(), expire_on_commit=False)


def get_session() -> Iterator[Session]:
    """FastAPI dependency. Tests override this with a temporary SQLite database."""
    with session_factory()() as session:
        yield session
