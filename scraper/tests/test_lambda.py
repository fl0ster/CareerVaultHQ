"""The scraper on AWS Lambda: the tick function's events, "run now" invoking it, runs left
behind by a stopped Lambda, the pass lock, and settings from SSM."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from careervault_scraper import api, aws_env, db
from careervault_scraper.api import create_app
from careervault_scraper.catalog import sync_sources
from careervault_scraper.scheduler import PASS_LOCK, Scheduler
from careervault_scraper.store import Run, Source
from tests.conftest import write_source


@pytest.fixture
def tick(settings, monkeypatch):
    monkeypatch.setattr(settings, "lambda_role", "tick")
    with TestClient(create_app(settings)) as client:
        yield client


@pytest.fixture
def ran(monkeypatch):
    keys: list[str] = []
    monkeypatch.setattr("careervault_scraper.scheduler.run_source", lambda s, key: keys.append(key))
    return keys


def _due(key: str) -> None:
    with db.session_factory()() as s:
        sync_sources(s)
        s.get(Source, key).next_scrape_at = datetime.now(UTC) - timedelta(minutes=1)
        s.commit()


def test_a_tick_event_makes_a_pass(tick, sources_dir, ran):
    write_source(sources_dir, "fake")
    assert tick.post("/_lambda/event", json={"action": "tick"}).json()["actions"]["fake"] == "planned"
    _due("fake")
    assert tick.post("/_lambda/event", json={}).json()["actions"]["fake"] == "ran"  # the schedule's default
    assert ran == ["fake"]


def test_a_tick_starts_nothing_past_its_budget(tick, settings, sources_dir, ran, monkeypatch):
    write_source(sources_dir, "fake")
    _due("fake")
    monkeypatch.setattr(settings, "tick_budget_seconds", 0)
    assert tick.post("/_lambda/event", json={"action": "tick"}).json()["actions"]["fake"] == "deferred"
    assert ran == []
    with db.session_factory()() as s:
        assert s.get(Source, "fake").next_scrape_at is not None  # still due for the next pass


def test_the_tick_resets_admin_passwords(tick):
    body = tick.post("/_lambda/event", json={"action": "admin-reset-password", "username": "ops"}).json()
    assert body["username"] == "ops" and len(body["password"]) >= 20
    assert tick.post("/_lambda/event", json={"action": "admin-reset-password", "username": ""}).status_code == 400
    assert tick.post("/_lambda/event", json={"action": "nope"}).status_code == 400


def test_only_the_tick_function_takes_events(client):
    assert client.post("/_lambda/event", json={"action": "tick"}).status_code in (404, 405)


def test_run_now_on_the_api_lambda_invokes_the_tick(settings, sources_dir, monkeypatch):
    write_source(sources_dir, "fake")
    monkeypatch.setattr(settings, "lambda_role", "api")
    monkeypatch.setattr(settings, "tick_function", "pica-scraper-tick")
    invoked = []
    monkeypatch.setattr(api, "invoke_tick", lambda name: lambda key: invoked.append((name, key)))
    with TestClient(create_app(settings)) as client:
        client.get("/v1/sources")
        assert client.post("/v1/sources/fake/run").status_code == 202
    assert invoked == [("pica-scraper-tick", "fake")]
    with db.session_factory()() as s:
        assert s.get(Source, "fake").run_requested is True  # the tick finds it in the database


def test_run_now_requested_during_a_pass_runs_in_it(settings, sources_dir, monkeypatch):
    write_source(sources_dir, "alpha")
    write_source(sources_dir, "beta")
    scheduler = Scheduler(db.session_factory(), settings)
    ran: list[str] = []

    def run_source(session, key):
        ran.append(key)
        if key == "alpha":
            scheduler.request_run("beta")  # while alpha is being scraped

    monkeypatch.setattr("careervault_scraper.scheduler.run_source", run_source)
    _due("alpha")
    actions = scheduler.tick()
    assert ran == ["alpha", "beta"] and actions["beta"] == "ran"
    with db.session_factory()() as s:
        assert s.get(Source, "beta").run_requested is False


def test_on_lambda_only_runs_older_than_a_lambda_lasts_are_failed(session, sources_dir):
    write_source(sources_dir, "fake")
    sync_sources(session)
    now = datetime.now(UTC)
    old = Run(source_key="fake", status="running", started_at=now - timedelta(minutes=20))
    recent = Run(source_key="fake", status="running", started_at=now - timedelta(minutes=1))
    session.add_all([old, recent])
    session.commit()

    db.init_db(stale_after=timedelta(seconds=960))
    session.expire_all()
    assert (old.status, recent.status) == ("failed", "running")
    db.init_db()  # off Lambda: a restart interrupted every run
    session.expire_all()
    assert recent.status == "failed"


def test_a_pass_running_elsewhere_blocks_this_one(settings, sources_dir, ran):
    if not settings.db.startswith("postgresql"):
        pytest.skip("the pass lock is Postgres's (SQLite: one process)")
    write_source(sources_dir, "fake")
    with db.get_engine().connect() as other:
        other.execute(text("SELECT pg_advisory_lock(:key)"), {"key": PASS_LOCK})
        assert Scheduler(db.session_factory(), settings).tick() == {}
        other.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": PASS_LOCK})
    assert Scheduler(db.session_factory(), settings).tick()["fake"] == "planned"


class FakeSsm:
    def __init__(self, parameters):
        self.parameters = parameters

    def get_paginator(self, name):
        return self

    def paginate(self, Path, **kwargs):  # noqa: N803 (boto3's name)
        yield {"Parameters": [{"Name": n, "Value": v} for n, v in self.parameters.items() if n.startswith(Path)]}


def test_settings_and_the_database_url_from_ssm():
    ssm = FakeSsm(
        {
            "/pica/prod/scraper/SCRAPER_OPENROUTER_API_KEY": "sk-or-1",
            "/pica/prod/scraper/SCRAPER_DB_PASSWORD": "p@ss",
            "/pica/prod/shared/SCRAPER_TOKEN": "feed",
            "/pica/prod/app/APP_DB_PASSWORD": "not mine",
        }
    )
    environ = {"PICA_SSM_PATH": "/pica/prod/scraper,/pica/prod/shared", "DB_HOST": "db.example"}
    aws_env.load(environ, lambda: ssm)
    assert environ["SCRAPER_OPENROUTER_API_KEY"] == "sk-or-1" and environ["SCRAPER_TOKEN"] == "feed"
    assert "APP_DB_PASSWORD" not in environ
    assert environ["SCRAPER_DB"] == (
        "postgresql+psycopg://scraper:p%40ss@db.example:5432/scraper?sslmode=require&connect_timeout=30"
    )
