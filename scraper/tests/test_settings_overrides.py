"""Settings changed on the config page (``careervault_scraper.overrides``)."""

import random
from datetime import UTC, datetime, timedelta

import pytest

from careervault_scraper import db, overrides
from careervault_scraper.catalog import sync_sources
from careervault_scraper.config import Settings
from careervault_scraper.scheduler import Scheduler
from careervault_scraper.store import Posting, Source
from tests.conftest import write_source

NOW = datetime(2026, 11, 30, 12, tzinfo=UTC)


def test_overrides_change_the_effective_settings_until_reset(client, settings):
    body = client.patch(
        "/v1/admin/settings",
        json={"interval_seconds": 7200, "retention_days": 7, "chat_model": "openai/gpt-5-mini", "allow_run_now": False},
    ).json()
    assert (body["interval_seconds"], body["retention_days"], body["chat_model"]) == (7200, 7, "openai/gpt-5-mini")
    assert body["allow_run_now"] is False
    assert body["origins"]["retention_days"] == "override" and body["origins"]["jitter_ratio"] == "default"
    assert client.get("/v1/meta").json()["retention_days"] == 7  # the feed's clients see it too
    assert client.get("/v1/meta").json()["capabilities"]["run_now"] is False
    assert client.post("/v1/sources/anything/run").status_code == 403

    back = client.delete("/v1/admin/settings/retention_days").json()
    assert back["retention_days"] == settings.retention_days and back["origins"]["retention_days"] == "default"
    back = client.patch("/v1/admin/settings", json={"chat_model": None}).json()
    assert back["chat_model"] == settings.openrouter_chat_model


def test_the_environment_is_reported_as_the_source(session):
    assert overrides.origins(session, Settings(retention_days=14))["retention_days"] == "env"


@pytest.mark.parametrize(
    "patch",
    [
        {"interval_seconds": 60},
        {"jitter_ratio": 2},
        {"retention_days": 0},
        {"chat_model": "bad model"},
        {"db": "sqlite://"},
        {"token": "x"},
        {"tick_period_seconds": 60},
    ],
)
def test_only_valid_values_of_editable_settings(client, patch):
    assert client.patch("/v1/admin/settings", json=patch).status_code == 422


def test_a_setting_the_page_cannot_change_cannot_be_reset(client):
    assert client.delete("/v1/admin/settings/db").status_code == 404


def test_the_scheduler_plans_with_the_overridden_interval(client, settings, sources_dir, monkeypatch):
    write_source(sources_dir, "fake")
    monkeypatch.setattr("careervault_scraper.scheduler.run_source", lambda s, key: None)
    client.patch("/v1/admin/settings", json={"interval_seconds": 3600, "jitter_ratio": 0})
    with db.session_factory()() as s:
        sync_sources(s)
        s.get(Source, "fake").last_run_at = NOW
        s.commit()
    scheduler = Scheduler(db.session_factory(), settings, rng=random.Random(0))

    scheduler.tick(NOW)
    with db.session_factory()() as s:
        assert s.get(Source, "fake").next_scrape_at.replace(tzinfo=UTC) == NOW + timedelta(hours=1)

    client.patch("/v1/admin/settings", json={"interval_seconds": 7200})  # re-plans the source
    scheduler.tick(NOW)
    with db.session_factory()() as s:
        assert s.get(Source, "fake").next_scrape_at.replace(tzinfo=UTC) == NOW + timedelta(hours=2)


def test_pruning_uses_the_overridden_retention(client, settings, sources_dir, monkeypatch):
    write_source(sources_dir, "fake")
    monkeypatch.setattr("careervault_scraper.scheduler.run_source", lambda s, key: None)
    now = datetime.now(UTC)
    with db.session_factory()() as s:
        sync_sources(s)
        s.add(
            Posting(
                source_key="fake",
                link="https://jobs.example.com/1",
                first_seen_at=now - timedelta(days=3),
                last_seen_at=now - timedelta(days=3),
            )
        )
        s.commit()
    Scheduler(db.session_factory(), settings).tick()
    with db.session_factory()() as s:
        assert s.query(Posting).count() == 1  # 30 days by default

    client.patch("/v1/admin/settings", json={"retention_days": 2})
    Scheduler(db.session_factory(), settings).tick()
    with db.session_factory()() as s:
        assert s.query(Posting).count() == 0
