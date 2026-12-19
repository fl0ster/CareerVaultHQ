"""``init_db`` migrates databases to the latest Alembic revision."""

from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

import app.models  # noqa: F401 - register the models on Base.metadata
from app.db import Base, alembic_config, init_db, make_engine, session_factory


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


def test_0016_drops_the_account_extras_and_keeps_the_account(tmp_path):
    """Upgrading a populated ``0015`` database keeps its account; downgrading brings the dropped
    tables and columns back."""
    from alembic import command
    from sqlalchemy import inspect

    engine = make_engine(f"sqlite:///{tmp_path / 'old.db'}")
    config = alembic_config()
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "0015")
    with engine.begin() as conn:
        conn.exec_driver_sql("INSERT INTO tenants (id, created_at) VALUES ('default', '2026-01-01')")
        conn.exec_driver_sql(
            "INSERT INTO users (username, password_hash, tenant_id, created_at, is_admin, llm_tokens_granted)"
            " VALUES ('me', 'x', 'default', '2026-01-01', 0, 0)"
        )
        conn.exec_driver_sql("INSERT INTO invite_codes (code, token_allowance, created_at) VALUES ('C', 1, '2026-01-01')")

    init_db(engine)
    assert_matches_models(engine)
    tables = inspect(engine).get_table_names()
    assert "invite_codes" not in tables and "early_access_requests" not in tables
    with engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT username, tenant_id FROM users").all() == [("me", "default")]

    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.downgrade(config, "0015")
    columns = {c["name"] for c in inspect(engine).get_columns("users")}
    assert {"is_admin", "llm_tokens_granted"} <= columns
    assert {"invite_codes", "early_access_requests"} <= set(inspect(engine).get_table_names())


def test_0019_reads_work_modes_from_locations(tmp_path):
    from alembic import command

    engine = make_engine(f"sqlite:///{tmp_path / 'old.db'}")
    config = alembic_config()
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "0018")
    rows = [("job", "Hybrid, Warsaw"), ("job", "Remote"), ("job", "Kraków"), ("job", None), ("education", "Remote")]
    with engine.begin() as conn:
        conn.exec_driver_sql("INSERT INTO tenants (id, created_at) VALUES ('default', '2026-01-01')")
        for kind, location in rows:
            conn.exec_driver_sql(
                "INSERT INTO work_history"
                " (tenant_id, kind, date_start, employer, role, location, tech, created_at, updated_at)"
                " VALUES ('default', ?, '2020-01-01', 'A', 'B', ?, '[]', '2026-01-01', '2026-01-01')",
                (kind, location),
            )

    init_db(engine)
    with engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT work_mode, location FROM work_history ORDER BY id").all() == [
            ("hybrid", "Warsaw"),
            ("remote", None),
            (None, "Kraków"),
            (None, None),
            (None, "Remote"),
        ]

    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.downgrade(config, "0018")
    with engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT kind, location FROM work_history ORDER BY id").all() == rows


def test_0020_reads_countries_from_locations(tmp_path):
    from alembic import command

    engine = make_engine(f"sqlite:///{tmp_path / 'old.db'}")
    config = alembic_config()
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "0019")
    locations = ["Warsaw, Poland", "Poland", "Atlanta, Georgia", "Kraków", None]
    with engine.begin() as conn:
        conn.exec_driver_sql("INSERT INTO tenants (id, created_at) VALUES ('default', '2026-01-01')")
        for location in locations:
            conn.exec_driver_sql(
                "INSERT INTO work_history"
                " (tenant_id, kind, date_start, employer, role, location, tech, created_at, updated_at)"
                " VALUES ('default', 'job', '2020-01-01', 'A', 'B', ?, '[]', '2026-01-01', '2026-01-01')",
                (location,),
            )

    init_db(engine)
    with engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT location, country FROM work_history ORDER BY id").all() == [
            ("Warsaw", "Poland"),
            (None, "Poland"),
            ("Atlanta, Georgia", None),
            ("Kraków", None),
            (None, None),
        ]

    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.downgrade(config, "0019")
    with engine.connect() as conn:
        assert [row[0] for row in conn.exec_driver_sql("SELECT location FROM work_history ORDER BY id")] == locations


def test_another_version_location_is_migrated_too(tmp_path, monkeypatch):
    """A deployment's own branch (``add_version_location``) runs after ours, and the account
    export still reads our revision."""
    from sqlalchemy import inspect

    from app import db
    from app.services.account_export import alembic_revision

    versions = tmp_path / "extra"
    versions.mkdir()
    (versions / "x0001_extra.py").write_text(
        "import sqlalchemy as sa\nfrom alembic import op\n"
        "revision = 'x0001'\ndown_revision = None\nbranch_labels = ('extra',)\ndepends_on = '0016'\n"
        "def upgrade():\n    op.create_table('extra_things', sa.Column('id', sa.Integer(), primary_key=True))\n"
        "def downgrade():\n    op.drop_table('extra_things')\n"
    )
    monkeypatch.setattr(db, "_extra_version_locations", [])
    db.add_version_location(versions)
    engine = make_engine(f"sqlite:///{tmp_path / 'x.db'}")
    init_db(engine)
    assert "extra_things" in inspect(engine).get_table_names()
    with session_factory(engine)() as session:
        assert alembic_revision(session) == ScriptDirectory.from_config(alembic_config(extra=False)).get_current_head()
