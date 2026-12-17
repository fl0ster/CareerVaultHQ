"""``init_db`` migrates databases to the latest Alembic revision."""

from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

import app.models  # noqa: F401 - register the models on Base.metadata
from app.db import Base, alembic_config, init_db, make_engine


def assert_at_head(engine) -> None:
    head = ScriptDirectory.from_config(alembic_config()).get_current_head()
    with engine.connect() as conn:
        assert MigrationContext.configure(conn).get_current_revision() == head


def assert_matches_models(engine) -> None:
    """The database is at the head revision and its schema is what ``app.models`` describes."""
    assert_at_head(engine)
    with engine.connect() as conn:
        context = MigrationContext.configure(conn, opts={"compare_type": True})
        assert compare_metadata(context, Base.metadata) == []


def test_migrations_match_the_models(tmp_path):
    """Fails when a model changed without a migration: add one with
    ``alembic revision --autogenerate -m "..."`` (see backend/README.md)."""
    engine = make_engine(f"sqlite:///{tmp_path / 'fresh.db'}")
    init_db(engine)
    assert_matches_models(engine)


def test_the_baseline_keeps_the_last_revision_id():
    """Databases migrated before the revisions were squashed are stamped ``0015``: the baseline
    must keep that id, or they would fail to start."""
    script = ScriptDirectory.from_config(alembic_config())
    assert [r.revision for r in script.walk_revisions()][-1] == "0015"


def test_init_db_leaves_foreign_keys_enforced_on_pooled_connections(tmp_path):
    """Migrations run with foreign keys off; that connection must not go back to the pool."""
    engine = make_engine(f"sqlite:///{tmp_path / 'fk.db'}")
    init_db(engine)  # applies the revisions
    with engine.connect() as conn:
        assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
    init_db(engine)  # nothing to apply
    with engine.connect() as conn:
        assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1


def test_test_database_matches_the_models(engine):
    """The database the suite runs on (Postgres with ``TEST_DATABASE_URL``) is migrated right."""
    assert_matches_models(engine)
