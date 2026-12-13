import os
import shutil

import pytest
from fakeredis import FakeStrictRedis
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api.auth import require_user
from app.config import Settings, get_settings
from app.db import Base, get_engine, get_session, init_db, make_engine, session_factory
from app.integrations.scraper import get_scraper
from app.llm_calls import load_model_overrides
from app.main import app
from app.models import ScrapeSource
from app.queue import TenantQueue, get_queue
from tests.fake_scraper import FakeScraper

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
"""Run the tests on this Postgres database instead of temporary SQLite files (CI does both).
Its role must own the database and not be a superuser, or row-level security is not tested."""


def ensure_source(session, key: str = "skillshot", **fields) -> ScrapeSource:
    """The ``scrape_sources`` row for ``key``, created (and flushed) if missing. Tests that
    build ``Job`` rows by hand need one because ``jobs.source_id`` is a foreign key."""
    row = session.scalar(select(ScrapeSource).where(ScrapeSource.key == key))
    if row is None:
        row = ScrapeSource(key=key, name=key.title(), url=f"https://{key}.example/jobs", **fields)
        session.add(row)
        session.flush()
    return row


@pytest.fixture(autouse=True)
def no_model_overrides(tmp_path, monkeypatch):
    """Ignore a developer's local ``llm_models.toml``: every test sees the defaults from
    ``app.llm_calls`` unless it writes its own override file."""
    monkeypatch.setenv("OPENROUTER_MODELS_FILE", str(tmp_path / "no-llm-models.toml"))
    # Nor a developer's real key from ``backend/.env``: tests that need one set it themselves.
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    get_settings.cache_clear()
    load_model_overrides.cache_clear()
    yield
    get_settings.cache_clear()
    load_model_overrides.cache_clear()


@pytest.fixture
def upload_root(tmp_path):
    return tmp_path / "uploads"


@pytest.fixture
def jobs_root(tmp_path):
    return tmp_path / "jobs"


@pytest.fixture
def cv_root(tmp_path):
    return tmp_path / "cv"


@pytest.fixture
def cv_import_root(tmp_path):
    return tmp_path / "cv_import"


@pytest.fixture
def fake_queue():
    # is_async=False would run jobs inline; keep them queued so tests exercise the API only.
    return TenantQueue("jobs", connection=FakeStrictRedis())


@pytest.fixture(scope="session")
def migrated_db(tmp_path_factory):
    """A SQLite file migrated to the latest revision once per test run; each test copies it.
    With ``TEST_DATABASE_URL``: that database, emptied and migrated once (an engine)."""
    if TEST_DATABASE_URL:
        engine = make_engine(TEST_DATABASE_URL)
        with engine.begin() as conn:
            conn.exec_driver_sql("DROP SCHEMA public CASCADE")
            conn.exec_driver_sql("CREATE SCHEMA public")
        init_db(engine)
        yield engine
        engine.dispose()
        return
    path = tmp_path_factory.mktemp("template") / "template.db"
    engine = make_engine(f"sqlite:///{path}")
    init_db(engine)
    with engine.connect() as conn:
        conn.exec_driver_sql("PRAGMA wal_checkpoint(TRUNCATE)")  # everything in the main file
    engine.dispose()
    yield path


@pytest.fixture
def engine(tmp_path, monkeypatch, migrated_db):
    """Temporary SQLite database (or the emptied Postgres one); ``app.db.get_engine`` is
    redirected to it."""
    if TEST_DATABASE_URL:
        tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
        with migrated_db.begin() as conn:  # TRUNCATE is not subject to row-level security
            conn.exec_driver_sql(f"TRUNCATE {tables} RESTART IDENTITY CASCADE")
        monkeypatch.setattr("app.db.get_engine", lambda: migrated_db)
        return migrated_db
    path = tmp_path / "test.db"
    shutil.copyfile(migrated_db, path)
    engine = make_engine(f"sqlite:///{path}")
    monkeypatch.setattr("app.db.get_engine", lambda: engine)
    return engine


@pytest.fixture
def db_session(engine):
    with session_factory(engine)() as session:
        yield session


@pytest.fixture
def scraper() -> FakeScraper:
    """In-memory stand-in for the scraper service (``app.integrations.scraper``)."""
    return FakeScraper()


@pytest.fixture
def client(upload_root, jobs_root, cv_root, cv_import_root, fake_queue, engine, scraper):
    settings = Settings(
        latex_upload_root=upload_root,
        latex_jobs_root=jobs_root,
        cv_root=cv_root,
        cv_import_upload_root=cv_import_root,
        cors_origins=[],
        database_url=engine.url.render_as_string(hide_password=False),
    )

    def override_session():
        with session_factory(engine)() as session:
            yield session

    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_queue] = lambda: fake_queue
    app.dependency_overrides[get_engine] = lambda: engine
    app.dependency_overrides[get_session] = override_session
    app.dependency_overrides[get_scraper] = lambda: scraper
    # Signed in as the default tenant (tests/test_auth.py signs in for real).
    app.dependency_overrides[require_user] = lambda: None
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()


def add_company(session, name: str):
    """The ``Company`` named ``name`` (by its deterministic id), flushed."""
    from app.services.companies import company_for

    return company_for(session, name)


@pytest.fixture
def managed(client, monkeypatch):
    """The API with ``MULTITENANT`` on (also for code reading the settings directly) and real
    sign-in: use ``sign_up`` for each user."""
    settings = app.dependency_overrides[get_settings]().model_copy(update={"multitenant": True})
    app.dependency_overrides[get_settings] = lambda: settings
    del app.dependency_overrides[require_user]
    monkeypatch.setenv("MULTITENANT", "true")
    get_settings.cache_clear()
    return client


def make_invite(tokens: int = 0) -> str:
    """A fresh invite code (``app.services.admin``) whose account starts with ``tokens``."""
    from app.services import admin

    with session_factory()() as session:
        return admin.create_invites(session, token_allowance=tokens)[0].code


def sign_up(username: str, *, tokens: int = 0) -> TestClient:
    """A browser of its own (cookie jar), signed up as ``username`` with a fresh invite code
    worth ``tokens``. HTTPS: the managed service's session cookie is Secure."""
    browser = TestClient(app, base_url="https://testserver")
    res = browser.post(
        "/api/auth/register",
        json={"username": username, "password": "correct horse", "invite_code": make_invite(tokens)},
    )
    assert res.status_code == 201, res.text
    return browser


def work_history_entry(client: TestClient, entry_id: int) -> dict | None:
    """The entry with ``entry_id`` as ``GET /api/work-history`` lists it, ``None`` when absent."""
    return next((e for e in client.get("/api/work-history").json() if e["id"] == entry_id), None)
