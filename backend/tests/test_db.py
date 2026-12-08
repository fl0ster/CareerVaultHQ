"""``init_db`` migrates databases to the latest Alembic revision: fresh ones, and the ones
created by older versions (before Alembic) with their data kept."""

import sqlite3

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, select

import app.models  # noqa: F401 - register the models on Base.metadata
from app.db import Base, alembic_config, init_db, make_engine, session_factory
from app.models import FeedState, JobParseResult, User
from app.services.cv_settings import get_cv_settings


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


def _baseline_metadata():
    """The frozen tables of the baseline revision (the models when Alembic was introduced)."""
    script = ScriptDirectory.from_config(alembic_config()).get_revision("0001")
    return script.module.metadata


def test_init_db_adopts_a_database_created_before_alembic(tmp_path):
    """A database ``create_all`` made from the models of the baseline: migrated to the head
    revision, and the rows stay."""
    engine = make_engine(f"sqlite:///{tmp_path / 'current.db'}")
    _baseline_metadata().create_all(engine)
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "INSERT INTO companies (id, name, notes, created_at, updated_at)"
            " VALUES ('acme', 'Acme', '', '2026-12-01', '2026-12-01')"
        )

    init_db(engine)
    init_db(engine)  # idempotent

    assert_matches_models(engine)
    with engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT name FROM companies").scalar() == "Acme"


def test_init_db_skips_columns_a_pre_alembic_run_already_added(tmp_path):
    """A database the old ``init_db`` patched from newer models, then stamped at the baseline:
    the later revisions must not add those columns again."""
    engine = make_engine(f"sqlite:///{tmp_path / 'patched.db'}")
    _baseline_metadata().create_all(engine)
    with engine.begin() as conn:
        conn.exec_driver_sql("ALTER TABLE companies ADD COLUMN filtered_out BOOLEAN DEFAULT '0' NOT NULL")
        conn.exec_driver_sql("ALTER TABLE job_evaluations ADD COLUMN growth_reach INTEGER")
        conn.exec_driver_sql("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY)")
        conn.exec_driver_sql("INSERT INTO alembic_version VALUES ('0001')")

    init_db(engine)

    assert_matches_models(engine)


def test_init_db_moves_education_off_the_candidate_details(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "CREATE TABLE candidate_details (id INTEGER PRIMARY KEY, first_name VARCHAR(128) NOT NULL DEFAULT '',"
            " education JSON, certifications JSON, consent_text TEXT)"
        )
        conn.exec_driver_sql("INSERT INTO candidate_details (first_name, education) VALUES ('Jane', '[]')")
        conn.exec_driver_sql(
            "CREATE TABLE work_history (id INTEGER PRIMARY KEY, date_start DATE NOT NULL, date_end DATE,"
            " employer VARCHAR(256) NOT NULL, role VARCHAR(256) NOT NULL, location VARCHAR(256), tech JSON,"
            " context TEXT, created_at DATETIME, updated_at DATETIME)"
        )
        conn.exec_driver_sql(
            "INSERT INTO work_history (date_start, employer, role, tech) VALUES ('2020-01-01', 'Acme', 'Dev', '[]')"
        )

    init_db(engine)
    init_db(engine)  # idempotent

    assert_at_head(engine)
    columns = {c["name"] for c in inspect(engine).get_columns("candidate_details")}
    assert not {"education", "certifications", "consent_text"} & columns
    assert {"first_name", "photo"} <= columns
    with engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT first_name FROM candidate_details").scalar() == "Jane"
        assert conn.exec_driver_sql("SELECT kind FROM work_history").scalar() == "job"  # existing rows are jobs
        assert conn.exec_driver_sql("SELECT transition FROM work_history").scalar() is None


def test_init_db_drops_the_per_call_openrouter_log(tmp_path):
    path = tmp_path / "old.db"
    # Seeded without foreign key enforcement: the parent tables come from ``create_all`` later.
    with sqlite3.connect(path) as conn:
        conn.executescript(
            """
            CREATE TABLE openrouter_calls (id INTEGER PRIMARY KEY, source VARCHAR(128) NOT NULL,
                kind VARCHAR(16) NOT NULL, model VARCHAR(128) NOT NULL, status VARCHAR(16) NOT NULL,
                input JSON NOT NULL, output JSON, cost FLOAT, created_at DATETIME);
            CREATE TABLE job_evaluations (id INTEGER PRIMARY KEY,
                job_parse_result_id INTEGER NOT NULL REFERENCES job_parse_results (id) ON DELETE CASCADE,
                candidate_profile_id INTEGER NOT NULL REFERENCES candidate_profiles (id) ON DELETE CASCADE,
                match_probability FLOAT NOT NULL,
                openrouter_call_id INTEGER REFERENCES openrouter_calls (id) ON DELETE SET NULL,
                explanation TEXT, created_at DATETIME,
                CONSTRAINT uq_job_evaluation_pair UNIQUE (job_parse_result_id, candidate_profile_id));
            CREATE INDEX ix_job_evaluations_openrouter_call_id ON job_evaluations (openrouter_call_id);
            INSERT INTO openrouter_calls (source, kind, model, status, input, cost)
                VALUES ('tasks.evaluate', 'decision', 'm', 'ok', '{"state": "a long prompt"}', 0.01);
            INSERT INTO job_evaluations (job_parse_result_id, candidate_profile_id, match_probability,
                openrouter_call_id, created_at) VALUES (1, 1, 0.5, 1, '2026-12-01 10:00:00');
            """
        )
    engine = make_engine(f"sqlite:///{path}")

    init_db(engine)
    init_db(engine)  # idempotent

    assert_at_head(engine)
    inspector = inspect(engine)
    assert not inspector.has_table("openrouter_calls")
    assert inspector.has_table("openrouter_usage")
    columns = {c["name"] for c in inspector.get_columns("job_evaluations")}
    assert "openrouter_call_id" not in columns
    assert "model" in columns
    assert not [i for i in inspector.get_indexes("job_evaluations") if "openrouter_call_id" in i["column_names"]]
    with engine.begin() as conn:
        assert conn.exec_driver_sql("SELECT match_probability, model FROM job_evaluations").one() == (0.5, None)
        # A foreign key left pointing at the dropped table would make this fail ("no such table").
        conn.exec_driver_sql("DELETE FROM job_evaluations")


def test_init_db_drops_a_column_named_in_a_table_level_foreign_key(tmp_path):
    """``create_all`` wrote the foreign key as a ``FOREIGN KEY(...)`` clause, which SQLite refuses
    to ``DROP COLUMN`` from: the table is rebuilt instead, keeping its rows and the rows of the
    tables that reference it."""
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as conn:
        conn.executescript(
            """
            CREATE TABLE openrouter_calls (id INTEGER PRIMARY KEY, source VARCHAR(128) NOT NULL,
                kind VARCHAR(16) NOT NULL, model VARCHAR(128) NOT NULL, status VARCHAR(16) NOT NULL,
                input JSON NOT NULL, output JSON, cost FLOAT, created_at DATETIME);
            CREATE TABLE job_evaluations (
                id INTEGER NOT NULL, job_parse_result_id INTEGER NOT NULL,
                candidate_profile_id INTEGER NOT NULL, match_probability FLOAT NOT NULL,
                openrouter_call_id INTEGER, explanation TEXT, created_at DATETIME NOT NULL,
                model VARCHAR(128),
                PRIMARY KEY (id),
                CONSTRAINT uq_job_evaluation_pair UNIQUE (job_parse_result_id, candidate_profile_id),
                FOREIGN KEY(job_parse_result_id) REFERENCES job_parse_results (id) ON DELETE CASCADE,
                FOREIGN KEY(candidate_profile_id) REFERENCES candidate_profiles (id) ON DELETE CASCADE,
                FOREIGN KEY(openrouter_call_id) REFERENCES openrouter_calls (id) ON DELETE SET NULL);
            CREATE INDEX ix_job_evaluations_job_parse_result_id ON job_evaluations (job_parse_result_id);
            INSERT INTO openrouter_calls (source, kind, model, status, input)
                VALUES ('tasks.evaluate', 'decision', 'm', 'ok', '{}');
            INSERT INTO job_evaluations (id, job_parse_result_id, candidate_profile_id, match_probability,
                openrouter_call_id, explanation, created_at, model)
                VALUES (7, 1, 1, 0.5, 1, 'fits', '2026-12-01 10:00:00', 'm');
            """
        )
    engine = make_engine(f"sqlite:///{path}")

    init_db(engine)
    init_db(engine)  # idempotent

    assert_at_head(engine)
    inspector = inspect(engine)
    assert not inspector.has_table("openrouter_calls")
    assert "openrouter_call_id" not in {c["name"] for c in inspector.get_columns("job_evaluations")}
    assert {i["name"] for i in inspector.get_indexes("job_evaluations")} >= {
        "ix_job_evaluations_job_parse_result_id",
        "ix_job_evaluations_candidate_profile_id",
    }
    with engine.begin() as conn:
        row = conn.exec_driver_sql("SELECT id, match_probability, explanation, model FROM job_evaluations").one()
        assert row == (7, 0.5, "fits", "m")
        assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
        conn.exec_driver_sql("DELETE FROM job_evaluations")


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


def test_existing_data_becomes_the_default_tenants(tmp_path):
    """A self-hosted database from before tenants: every row is the ``default`` tenant's, the
    single-row settings stay found, and jobs still point at their companies."""
    engine = make_engine(f"sqlite:///{tmp_path / 'pi.db'}")
    with engine.connect() as conn:
        config = alembic_config()
        config.attributes["connection"] = conn
        command.upgrade(config, "0003")
        conn.commit()
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "INSERT INTO companies (id, name, notes, filtered_out, created_at, updated_at)"
            " VALUES ('acme', 'Acme', 'mine', 0, '2026-12-01', '2026-12-01')"
        )
        conn.exec_driver_sql(
            "INSERT INTO scrape_sources (key, name, enabled, health, created_at, updated_at)"
            " VALUES ('manual', 'Manual', 1, 'unknown', '2026-12-01', '2026-12-01')"
        )
        conn.exec_driver_sql("INSERT INTO jobs (link, source_id) VALUES ('https://x.io/1', 1)")
        conn.exec_driver_sql(
            "INSERT INTO job_parse_results (job_id, company_id, parsed_at) VALUES (1, 'acme', '2026-12-01')"
        )
        conn.exec_driver_sql("INSERT INTO feed_state (stream, cursor) VALUES ('origin', 0)")
        conn.exec_driver_sql("INSERT INTO cv_settings (id, consent_text, updated_at) VALUES (1, 'I agree', '2026-12-01')")

    init_db(engine)

    assert_matches_models(engine)
    with session_factory(engine)() as session:
        parsed = session.scalar(select(JobParseResult))
        assert parsed.tenant_id == "default"
        assert parsed.company.notes == "mine"
        assert session.scalar(select(FeedState.tenant_id)) == "default"
        assert get_cv_settings(session).consent_text == "I agree"


def test_existing_accounts_skip_the_setup_wizard(tmp_path):
    """Accounts from before the wizard have been using the app: they are marked onboarded."""
    engine = make_engine(f"sqlite:///{tmp_path / 'pi.db'}")
    with engine.connect() as conn:
        config = alembic_config()
        config.attributes["connection"] = conn
        command.upgrade(config, "0007")
        conn.commit()
    with engine.begin() as conn:
        conn.exec_driver_sql("INSERT INTO tenants (id, created_at) VALUES ('default', '2026-12-01')")
        conn.exec_driver_sql(
            "INSERT INTO users (username, password_hash, tenant_id, created_at)"
            " VALUES ('admin', 'x', 'default', '2026-12-01 10:00:00')"
        )

    init_db(engine)

    assert_matches_models(engine)
    with session_factory(engine)() as session:
        assert session.scalar(select(User.onboarded_at)) is not None
