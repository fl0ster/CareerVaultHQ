"""``/api/queue``: current and pending background jobs."""

from rq.executions import Execution

from app.tasks.ingest import ingest_postings

BASE = "/api/queue"


def test_empty_queue(client):
    assert client.get(BASE).json() == {"current": None, "pending": [], "pending_count": 0, "ahead": None}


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
