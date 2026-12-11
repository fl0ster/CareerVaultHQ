"""``/api/queue``: current and pending background jobs."""

from rq.executions import Execution

from app.queue import feed_queue_for
from app.tasks.ingest import ingest_postings

BASE = "/api/queue"


def test_empty_queue(client):
    assert client.get(BASE).json() == {"current": None, "pending": [], "pending_count": 0}


def test_reports_current_and_pending_in_order(client, fake_queue):
    first = fake_queue.enqueue(ingest_postings, job_id="a" * 32)
    second = fake_queue.enqueue(ingest_postings, job_id="b" * 32, description="job feed sync")

    # Simulate the worker having picked up ``first``.
    fake_queue.remove(first)
    first.set_status("started")
    with fake_queue.connection.pipeline() as pipe:
        Execution.create(first, ttl=600, pipeline=pipe)
        pipe.execute()

    body = client.get(BASE).json()
    assert body["current"]["job_id"] == first.id
    assert body["current"]["kind"] == "ingest_postings"
    assert body["current"]["description"] == "ingest_postings()"
    assert body["current"]["status"] == "started"
    assert body["pending_count"] == 1
    assert [p["job_id"] for p in body["pending"]] == [second.id]
    assert body["pending"][0]["description"] == "job feed sync"
    assert body["pending"][0]["status"] == "queued"


def test_feed_evaluations_are_listed_after_the_main_queue(client, fake_queue):
    feed = feed_queue_for(fake_queue)
    scored = feed.enqueue(print, job_id="f" * 32, meta={"title": "Data Engineer", "company": "ACME"})
    feed.enqueue(print, job_id="g" * 32)
    cv = fake_queue.enqueue(ingest_postings, job_id="c" * 32)

    body = client.get(BASE).json()
    assert [(p["job_id"], p["queue"]) for p in body["pending"]] == [
        (cv.id, "main"),
        (scored.id, "feed"),
        ("g" * 32, "feed"),
    ]
    assert body["pending"][1]["meta"]["title"] == "Data Engineer"
    assert body["pending_count"] == 3
    # ``limit`` caps the combined list; the count stays whole.
    limited = client.get(BASE, params={"limit": 2}).json()
    assert [p["job_id"] for p in limited["pending"]] == [cv.id, scored.id]
    assert limited["pending_count"] == 3
