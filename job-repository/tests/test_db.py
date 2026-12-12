"""``init_db`` on a database from before role categories: the columns are added and the
stored parsed postings get "other" (their pages are not re-parsed), nothing else changes."""

from datetime import UTC, datetime

from sqlalchemy import create_engine, inspect, text

from careervault_job_repository import db

OLD_POSTINGS = """
CREATE TABLE postings (
    id INTEGER PRIMARY KEY AUTOINCREMENT, source_key VARCHAR(64), link VARCHAR(2048) UNIQUE,
    html TEXT, title TEXT, company_raw TEXT, company_key VARCHAR(256), description TEXT,
    salary JSON, work_mode VARCHAR(16), parse_error TEXT, first_seen_at DATETIME,
    last_seen_at DATETIME, enrichment JSON, enriched_at DATETIME
)
"""


def test_init_db_adds_role_categories_and_marks_old_postings_other(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    now = datetime.now(UTC).isoformat()
    with engine.begin() as conn:
        conn.execute(text(OLD_POSTINGS))
        for n, (title, error) in enumerate([("QA Engineer", None), ("Ślusarz", None), (None, "boom")]):
            conn.execute(
                text(
                    "INSERT INTO postings (source_key, link, html, title, parse_error, first_seen_at, last_seen_at)"
                    " VALUES ('dropin', :link, '<html></html>', :title, :error, :now, :now)"
                ),
                {"link": f"https://x/{n}", "title": title, "error": error, "now": now},
            )

    db.init_db(engine)
    db.init_db(engine)  # idempotent

    columns = {c["name"] for c in inspect(engine).get_columns("postings")}
    assert {"role_category", "role_category_raw"} <= columns
    indexes = {i["name"] for i in inspect(engine).get_indexes("postings")}
    assert {"ix_postings_role_category", "ix_postings_source_company"} <= indexes
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT title, role_category FROM postings ORDER BY id")).all()
    assert rows == [("QA Engineer", "other"), ("Ślusarz", "other"), (None, None)]  # unparsed postings are not served
