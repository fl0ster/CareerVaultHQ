"""``/api/sources``: listing (synced with the job feed) and subscribing to sources, plus
``/api/sources/feed`` (the feed connection)."""

from datetime import UTC, datetime

from app import models
from app.integrations.scraper.models import Capabilities

BASE = "/api/sources"
RUN = datetime(2026, 11, 30, 10, tzinfo=UTC)


def test_list_syncs_feed_and_reports_health_and_relevance(client, scraper):
    scraper.add_source(
        "skillshot", url="https://www.skillshot.pl/jobs", last_run_at=RUN, last_scraped_count=19, interval_seconds=43200
    )
    (skillshot,) = client.get(BASE).json()
    assert skillshot["key"] == "skillshot" and skillshot["name"] == "Skillshot"
    assert skillshot["enabled"] is True and skillshot["health"] == "healthy"
    assert skillshot["last_run_at"] == "2026-11-30T10:00:00Z"
    assert skillshot["last_scraped_count"] == 19 and skillshot["interval_seconds"] == 43200
    assert skillshot["truncated_at"] is None
    assert skillshot["relevance"] == {"job_count": 0, "evaluated_count": 0, "avg_match": None, "good_match_share": None}


def test_list_falls_back_to_last_known_rows_when_scraper_is_down(client, scraper):
    scraper.add_source("skillshot")
    client.get(BASE)
    scraper.down = True
    assert [s["key"] for s in client.get(BASE).json()] == ["skillshot"]


def test_list_hides_manual_pseudo_source(client, scraper, db_session):
    from app.services.sources import manual_source

    manual_source(db_session)
    db_session.commit()
    assert client.get(BASE).json() == []


def test_patch_toggles_subscription(client, scraper, db_session):
    scraper.add_source("skillshot")
    client.get(BASE)
    res = client.patch(f"{BASE}/skillshot", json={"enabled": False})
    assert res.status_code == 200 and res.json()["enabled"] is False
    db_session.expire_all()
    assert db_session.query(models.ScrapeSource).filter_by(key="skillshot").one().enabled is False
    # The next sync from the feed keeps the user's choice.
    assert client.get(BASE).json()[0]["enabled"] is False


def test_patch_rejects_unknown_manual_and_bad_payloads(client, scraper, db_session):
    from app.services.sources import manual_source

    manual_source(db_session)
    db_session.commit()
    assert client.patch(f"{BASE}/nope", json={"enabled": False}).status_code == 404
    assert client.patch(f"{BASE}/manual", json={"enabled": True}).status_code == 404
    scraper.add_source("skillshot")
    client.get(BASE)
    assert client.patch(f"{BASE}/skillshot", json={"enabled": "maybe"}).status_code == 422
    assert client.patch(f"{BASE}/skillshot", json={}).status_code == 422


def test_feed_status(client, scraper, db_session):
    scraper.capabilities = Capabilities(run_now=False, extract=True, enrich=True)
    body = client.get(f"{BASE}/feed").json()
    assert body["reachable"] is True and body["version"] == "test" and body["retention_days"] == 30
    assert body["capabilities"] == {"run_now": False, "extract": True, "enrich": True}
    assert body["last_sync_at"] is None and body["error"] is None

    db_session.add(models.FeedState(stream=models.FeedState.ORIGIN, value="x", last_sync_at=RUN, last_error="HTTP 401"))
    db_session.commit()
    scraper.down = True
    body = client.get(f"{BASE}/feed").json()
    assert body["reachable"] is False and "unreachable" in body["error"]
    assert body["last_sync_at"] == "2026-11-30T10:00:00Z" and body["last_sync_error"] == "HTTP 401"


def test_truncated_sources_are_reported(client, scraper, db_session):
    scraper.add_source("skillshot")
    db_session.add(models.FeedState(stream=models.FeedState.postings("skillshot"), cursor=5, truncated_at=RUN))
    db_session.commit()
    assert client.get(BASE).json()[0]["truncated_at"] == "2026-11-30T10:00:00Z"
