"""The config page and ``/v1/admin``: per-source scheduling, runs, effective settings."""

from datetime import UTC, datetime, timedelta

from careervault_scraper import db
from careervault_scraper.scheduler import Scheduler
from careervault_scraper.store import Run, Source
from tests.conftest import write_source

NOW = datetime(2026, 11, 30, 12, tzinfo=UTC)


def test_page_is_served_without_token(client, settings, monkeypatch):
    monkeypatch.setattr(settings, "token", "feed")
    for path in ("/", "/admin"):
        res = client.get(path)
        assert res.status_code == 200 and "CareerVaultHQ scraper" in res.text


def test_admin_token_separate_from_feed_token(client, settings, monkeypatch):
    monkeypatch.setattr(settings, "token", "feed")
    monkeypatch.setattr(settings, "admin_token", "admin")
    assert client.get("/v1/admin/config").status_code == 401
    assert client.get("/v1/admin/config", headers={"Authorization": "Bearer feed"}).status_code == 401
    assert client.get("/v1/admin/config", headers={"Authorization": "Bearer admin"}).status_code == 200
    # Without an admin token the feed token opens the page.
    monkeypatch.setattr(settings, "admin_token", "")
    assert client.get("/v1/admin/config", headers={"Authorization": "Bearer feed"}).status_code == 200


def test_config_reports_settings_without_secrets(client, settings, monkeypatch):
    monkeypatch.setattr(settings, "token", "feed")
    monkeypatch.setattr(settings, "openrouter_api_key", "sk-secret")
    body = client.get("/v1/admin/config", headers={"Authorization": "Bearer feed"}).json()
    assert body["token_set"] is True and body["admin_token_set"] is False and body["enrichment_enabled"] is True
    assert body["retention_days"] == 30 and body["postings"] == 0 and body["company_key_version"] == 1
    assert "sk-secret" not in str(body) and "feed" not in str(body.values())


def test_patch_source_enabled_and_interval(client, sources_dir, session):
    write_source(sources_dir, "fake")
    client.get("/v1/admin/sources")
    session.get(Source, "fake").next_scrape_at = NOW
    session.commit()

    body = client.patch("/v1/admin/sources/fake", json={"enabled": False, "interval_seconds": 3600}).json()
    assert body["enabled"] is False and body["interval_seconds"] == 3600 and body["interval_override_seconds"] == 3600
    assert body["next_scrape_at"] is None
    session.expire_all()
    assert session.get(Source, "fake").next_scrape_at is None  # re-planned on the next tick

    # The feed's source list shows the same state.
    (fake,) = [s for s in client.get("/v1/sources").json() if s["key"] == "fake"]
    assert fake["enabled"] is False

    reset = client.patch("/v1/admin/sources/fake", json={"interval_seconds": None}).json()
    assert reset["interval_override_seconds"] is None and reset["enabled"] is False
    assert client.patch("/v1/admin/sources/fake", json={"interval_seconds": 60}).status_code == 422
    assert client.patch("/v1/admin/sources/nope", json={"enabled": True}).status_code == 404


def test_admin_run_works_when_clients_may_not(client, sources_dir, settings, monkeypatch):
    write_source(sources_dir, "fake")
    client.get("/v1/admin/sources")
    monkeypatch.setattr(settings, "allow_run_now", False)
    assert client.post("/v1/sources/fake/run").status_code == 403
    assert client.post("/v1/admin/sources/fake/run").status_code == 202
    assert client.post("/v1/admin/sources/nope/run").status_code == 404


def test_runs_newest_first(client, session, sources_dir):
    write_source(sources_dir, "fake")
    client.get("/v1/admin/sources")
    session.add_all(
        [Run(source_key="fake", status="finished", new_count=2), Run(source_key="fake", status="failed", error="boom")]
    )
    session.commit()
    runs = client.get("/v1/admin/runs").json()
    assert [r["status"] for r in runs] == ["failed", "finished"] and runs[0]["error"] == "boom"


def test_scheduler_skips_disabled_and_uses_source_interval(settings, sources_dir, monkeypatch):
    write_source(sources_dir, "fake")
    write_source(sources_dir, "off")
    ran = []
    monkeypatch.setattr("careervault_scraper.scheduler.run_source", lambda s, key: ran.append(key))
    scheduler = Scheduler(db.session_factory(), settings)
    scheduler.tick(NOW)  # sync + plan
    with db.session_factory()() as s:
        s.get(Source, "off").enabled = False
        fake = s.get(Source, "fake")
        fake.interval_seconds = 3600
        fake.last_run_at = NOW
        fake.next_scrape_at = None
        s.commit()

    actions = scheduler.tick(NOW)
    assert "off" not in actions
    with db.session_factory()() as s:
        planned = s.get(Source, "fake").next_scrape_at.replace(tzinfo=UTC)
    assert NOW + timedelta(hours=1) <= planned <= NOW + timedelta(hours=1.1)

    scheduler.request_run("off")  # run now works for a disabled source
    assert scheduler.tick(NOW)["off"] == "ran" and "off" in ran
    with db.session_factory()() as s:
        assert s.get(Source, "off").next_scrape_at is None  # still not scheduled
