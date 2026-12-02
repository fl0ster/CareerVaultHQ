"""``init_db`` brings databases created by older versions up to the current models."""

import sqlite3

from sqlalchemy import inspect

from app.db import init_db, make_engine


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

    inspector = inspect(engine)
    assert not inspector.has_table("openrouter_calls")
    assert not inspector.has_table("job_evaluations__rebuild")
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
