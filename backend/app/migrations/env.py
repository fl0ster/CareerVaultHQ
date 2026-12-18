"""Alembic environment of the backend database.

Run either by ``app.db.init_db`` (which hands over an open connection in
``config.attributes["connection"]``) or by the ``alembic`` CLI from ``backend/``, which
connects to the app's ``DATABASE_URL``.
"""

from __future__ import annotations

from alembic import context
from sqlalchemy import Connection

import app.models  # noqa: F401 - register the models on Base.metadata
from app.config import get_settings
from app.db import Base, make_engine

target_metadata = Base.metadata


def _run(connection: Connection) -> None:
    if connection.dialect.name == "sqlite":
        # Batch mode drops and recreates tables: with foreign keys enforced that would delete
        # (ON DELETE CASCADE) or refuse to drop the rows referencing them. SQLite ignores this
        # pragma inside a transaction, so it is set before the migration's transaction begins.
        # It cannot be reliably turned back on afterwards (the alembic_version write leaves a
        # transaction open), so the connection is discarded instead: init_db invalidates it,
        # the CLI path disposes of its engine.
        connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        # SQLite cannot ALTER most of a table: batch mode recreates the table instead.
        render_as_batch=True,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_offline() -> None:
    context.configure(
        url=get_settings().database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        render_as_batch=True,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connection = context.config.attributes.get("connection")
    if connection is not None:
        _run(connection)
        return
    engine = make_engine(get_settings().database_url)
    try:
        with engine.connect() as connection:
            _run(connection)
            connection.commit()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
