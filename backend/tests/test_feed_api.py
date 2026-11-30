"""``/api/feed``: feed status for the Jobs page and syncing on demand."""

from datetime import UTC, datetime, timedelta

from rq.job import JobStatus

from app import models
from app.scheduler.feed import FEED_SYNC_JOB_ID

BASE = "/api/feed"


def test_healthy_feed_is_ok(client, scraper):
    body = client.get(BASE).json()
    assert body["ok"] is True and body["reachable"] is True and body["managed"] is False
    assert body["error"] is None and body["truncated"] == []


def test_unreachable_scraper_is_an_issue(client, scraper):
    scraper.down = True
    body = client.get(BASE).json()
    assert body["ok"] is False and body["reachable"] is False and "unreachable" in body["error"]


def test_failed_last_sync_and_recent_truncation_are_issues(client, scraper, db_session):
    now = datetime.now(UTC)
    db_session.add_all(
        [
            models.FeedState(stream=models.FeedState.ORIGIN, value="x", last_sync_at=now, last_error="HTTP 401"),
            models.FeedState(stream=models.FeedState.postings("skillshot"), cursor=3, truncated_at=now),
            models.FeedState(stream=models.FeedState.postings("old"), cursor=3, truncated_at=now - timedelta(days=30)),
        ]
    )
    db_session.commit()
    body = client.get(BASE).json()
    assert body["ok"] is False and body["last_sync_error"] == "HTTP 401"
    assert [t["source"] for t in body["truncated"]] == ["skillshot"]  # old notices expire


def test_sync_enqueues_once_and_reports_status(client, fake_queue):
    first = client.post(f"{BASE}/sync")
    assert first.status_code == 202
    job = first.json()
    assert job["job_id"] == FEED_SYNC_JOB_ID and job["status"] == "queued"
    (queued,) = fake_queue.jobs
    assert queued.func_name == "app.tasks.ingest.ingest_postings"

    # A sync already queued (e.g. the scheduled one) is followed, not duplicated.
    assert client.post(f"{BASE}/sync").json()["job_id"] == FEED_SYNC_JOB_ID
    assert len(fake_queue.jobs) == 1

    assert client.get(f"{BASE}/sync/{FEED_SYNC_JOB_ID}").json()["status"] == "queued"
    assert client.get(f"{BASE}/sync/nope").status_code == 404

    queued.set_status(JobStatus.FINISHED)
    assert client.post(f"{BASE}/sync").json()["status"] == "queued"  # finished one replaced
