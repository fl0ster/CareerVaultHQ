import random
from datetime import UTC, datetime, timedelta

from careervault_scraper import db
from careervault_scraper.scheduler import Scheduler
from careervault_scraper.store import Source
from tests.conftest import write_source

NOW = datetime(2026, 11, 30, 12, tzinfo=UTC)


def _scheduler(settings):
    return Scheduler(db.session_factory(), settings, rng=random.Random(0))


def test_plan_then_run_when_due(settings, sources_dir, session, monkeypatch):
    write_source(sources_dir, "fake")
    ran = []
    monkeypatch.setattr("careervault_scraper.scheduler.run_source", lambda s, key: ran.append(key))
    scheduler = _scheduler(settings)

    actions = scheduler.tick(NOW)
    assert actions["fake"] == "planned"
    planned = session.get(Source, "fake").next_scrape_at
    assert planned.replace(tzinfo=UTC) - NOW <= timedelta(seconds=settings.interval_seconds * settings.jitter_ratio)

    actions = scheduler.tick(NOW + timedelta(seconds=settings.interval_seconds))
    assert actions["fake"] == "ran" and "fake" in ran


def test_request_run_makes_source_due(settings, sources_dir, monkeypatch):
    write_source(sources_dir, "fake")
    monkeypatch.setattr("careervault_scraper.scheduler.run_source", lambda s, key: None)
    scheduler = _scheduler(settings)
    scheduler.tick(NOW)
    with db.session_factory()() as s:
        s.get(Source, "fake").next_scrape_at = NOW + timedelta(days=1)
        s.commit()
    scheduler.request_run("fake")
    assert scheduler.tick()["fake"] == "ran"
