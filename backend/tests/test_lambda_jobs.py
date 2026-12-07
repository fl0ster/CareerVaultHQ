"""Background jobs on the serverless backend: rows in ``background_jobs`` plus an SQS message
each (``app.lambda_jobs``), with a fake sender and ``run_message`` called inline."""

from datetime import timedelta

import pytest
from rq.exceptions import NoSuchJobError
from rq.job import JobStatus
from rq.results import Result

from app import lambda_jobs
from app.api.routes import queue_status  # noqa: F401  (the route under test)
from app.lambda_jobs import LambdaQueue, purge_expired, run_message
from app.main import app
from app.models import BackgroundJob
from app.queue import current_job_id, fetch_tenant_job, get_queue, queue_stats
from app.tenancy import current_tenant, tenant_context

CALLS: list[str] = []


def echo(*args, **kwargs):
    CALLS.append(current_tenant.get())
    return {
        "tenant": current_tenant.get(),
        "job": current_job_id(),
        "left": lambda_jobs.deadline_left(),
        "args": list(args),
        "kwargs": kwargs,
    }


def boom():
    raise ValueError("no luck")


@pytest.fixture
def sent():
    return []


@pytest.fixture
def lq(engine, sent):
    CALLS.clear()
    return LambdaQueue("jobs", sent.append)


def test_enqueue_commits_the_job_and_sends_one_message(lq, sent):
    job = lq.enqueue(echo, 1, b=2, job_id="j1", meta={"kind": "x"}, description="echo 1", job_timeout=60)
    assert job.id == "j1" and job.get_status(refresh=False) == JobStatus.QUEUED
    assert sent == [{"tenant": "default", "job": "j1"}]
    fetched = lq.fetch_job("j1")
    assert fetched.func_name == "tests.test_lambda_jobs.echo"
    assert (fetched.args, fetched.kwargs) == ((1,), {"b": 2})
    assert (fetched.meta, fetched.description, fetched.timeout) == ({"kind": "x"}, "echo 1", 60)
    assert lq.get_job_ids() == ["j1"] and lq.count == 1
    assert CALLS == []  # nothing runs until the worker gets the message


def test_a_job_runs_as_its_tenant_and_keeps_its_result(lq, sent):
    with tenant_context("alice"):
        lq.enqueue(echo, "x", job_id="j1")
    assert sent == [{"tenant": "alice", "job": "j1"}]

    assert run_message(sent[0]) == "finished"

    with tenant_context("alice"):
        job = fetch_tenant_job("j1", lq)
        assert job.get_status() == JobStatus.FINISHED
        value = job.return_value()
        assert (value["tenant"], value["job"], value["args"]) == ("alice", "j1", ["x"])
        assert 0 < value["left"] <= lambda_jobs.DEFAULT_TIMEOUT
        result = job.latest_result()
        assert result.type == Result.Type.SUCCESSFUL and result.return_value == value
    assert current_job_id() is None and lambda_jobs.deadline_left() is None  # reset after the job


def test_another_tenants_job_is_unknown(lq, sent):
    with tenant_context("alice"):
        lq.enqueue(echo, job_id="j1")
    with tenant_context("bob"):
        assert lq.fetch_job("j1") is None
        assert lq.get_job_ids() == [] and lq.queued_jobs() == []
        with pytest.raises(NoSuchJobError):
            fetch_tenant_job("j1", lq)


def test_a_failure_keeps_the_traceback(lq, sent):
    lq.enqueue(boom, job_id="j1")
    assert run_message(sent[0]) == "failed"
    job = lq.fetch_job("j1")
    assert job.get_status() == JobStatus.FAILED and job.return_value() is None
    result = job.latest_result()
    assert result.type == Result.Type.FAILED and "ValueError: no luck" in result.exc_string
    assert [j.id for j in lq.failed_jobs()] == ["j1"]


def test_result_ttl_zero_keeps_nothing(lq, sent):
    lq.enqueue(echo, job_id="j1", result_ttl=0)
    assert run_message(sent[0]) == "finished"
    assert lq.fetch_job("j1") is None


def test_a_finished_job_expires_after_its_result_ttl(lq, sent, db_session, monkeypatch):
    lq.enqueue(echo, job_id="j1", result_ttl=60)
    run_message(sent[0])
    later = lambda_jobs._utcnow() + timedelta(seconds=61)
    monkeypatch.setattr(lambda_jobs, "_utcnow", lambda: later)
    assert lq.fetch_job("j1") is None
    assert purge_expired(later) == 1
    assert db_session.get(BackgroundJob, "j1") is None


def test_a_redelivered_started_job_is_failed_not_run_again(lq, sent, db_session):
    lq.enqueue(echo, job_id="j1")
    db_session.get(BackgroundJob, "j1").status = "started"  # the worker died while it ran
    db_session.commit()

    assert run_message(sent[0]) == "stopped"
    assert CALLS == []
    job = lq.fetch_job("j1")
    assert job.get_status() == JobStatus.FAILED and job.latest_result().exc_string == lambda_jobs.STOPPED
    assert run_message(sent[0]) == "skipped"  # a further delivery does nothing


def test_an_unknown_job_is_skipped(engine):
    assert run_message({"tenant": "default", "job": "nope"}) == "skipped"


def test_the_timeout_is_clamped_to_the_worker_budget(lq):
    assert lq.enqueue(echo, job_id="j1", job_timeout=3600).timeout == 840


def test_a_job_whose_message_cannot_be_sent_is_failed(engine):
    def broken(message):
        raise RuntimeError("SQS is down")

    queue = LambdaQueue("jobs", broken)
    with pytest.raises(RuntimeError):
        queue.enqueue(echo, job_id="j1")
    assert queue.fetch_job("j1").get_status() == JobStatus.FAILED


def test_an_existing_job_id_is_replaced(lq, sent):
    lq.enqueue(echo, 1, job_id="j1")
    lq.enqueue(echo, 2, job_id="j1")
    assert lq.count == 1 and lq.fetch_job("j1").args == (2,)


def test_queue_stats(lq, sent):
    lq.enqueue(echo, job_id="a")
    lq.enqueue(boom, job_id="b")
    run_message(sent[1])
    stats = queue_stats(lq)
    assert (stats["depth"], stats["failed"]) == (1.0, 1.0) and stats["oldest_seconds"] >= 0


def test_queue_status_lists_the_tenants_jobs(client, lq, sent, db_session):
    app.dependency_overrides[get_queue] = lambda: lq
    lq.enqueue(echo, job_id="a", description="first")
    lq.enqueue(echo, job_id="b", description="second")
    with tenant_context("bob"):
        lq.enqueue(echo, job_id="c")
    db_session.get(BackgroundJob, "a").status = "started"
    db_session.commit()

    body = client.get("/api/queue").json()
    assert body["current"]["job_id"] == "a" and body["current"]["kind"] == "echo"
    assert [j["job_id"] for j in body["pending"]] == ["b"]
    assert (body["pending_count"], body["ahead"]) == (1, None)


def test_get_queue_is_the_lambda_queue_with_a_queue_url(monkeypatch):
    from app.config import get_settings

    monkeypatch.setenv("JOB_QUEUE_URL", "https://sqs.eu-central-1.amazonaws.com/1/pica-jobs")
    get_settings.cache_clear()
    queue = get_queue()
    assert isinstance(queue, LambdaQueue) and queue.connection is None
