"""``parse_job``: hand-entered jobs (feed jobs arrive parsed, see ``test_ingest``)."""

import importlib

import pytest
from fakeredis import FakeStrictRedis
from rq import Queue
from sqlalchemy import func, select

from app import models
from app.db import session_factory
from app.services.sources import manual_source
from app.tasks.parse import manual
from tests.conftest import add_company

parse_task = importlib.import_module("app.tasks.parse.parse")

DESCRIPTION = "We need a Unity dev. Wynagrodzenie 10 000 - 12 000 PLN brutto. Praca zdalna."


@pytest.fixture
def evaluate_queue(monkeypatch):
    queue = Queue("jobs", connection=FakeStrictRedis())
    monkeypatch.setattr(parse_task, "get_queue", lambda: queue)
    return queue


@pytest.fixture
def task_engine(engine, monkeypatch, evaluate_queue):
    monkeypatch.setattr(parse_task, "session_factory", lambda: session_factory(engine))
    return engine


def _make_pending(engine, *, title="Unity Dev ", company="ACME", description=DESCRIPTION, html=None) -> int:
    with session_factory(engine)() as session:
        job = models.Job(
            link=f"manual:{title}",
            source=manual_source(session),
            html=html if html is not None else manual.to_html(title, company, description),
        )
        pending = models.PendingJobParseRun(job=job)
        session.add_all([job, pending])
        session.commit()
        return pending.id


def _parsed(engine, pending_id):
    with session_factory(engine)() as session:
        job_id = session.get(models.PendingJobParseRun, pending_id).job_id
        return session.scalar(select(models.JobParseResult).where(models.JobParseResult.job_id == job_id))


def test_parse_job_stores_fields_salary_work_mode_and_company(task_engine):
    with session_factory(task_engine)() as session:
        acme = add_company(session, "ACME S.A.")  # e.g. known from the feed
        acme.tag = "favourite"
        session.commit()
    pending_id = _make_pending(task_engine, company="Acme")

    result = parse_task.parse_job(pending_id)

    assert result["title"] == "Unity Dev" and result["company"] == "ACME S.A." and result["company_id"] == "acme"
    parsed = _parsed(task_engine, pending_id)
    assert parsed.title == "Unity Dev" and parsed.description == DESCRIPTION
    assert (parsed.salary["min"], parsed.salary["max"], parsed.salary["currency"]) == (10000, 12000, "PLN")
    assert parsed.work_mode == "remote"
    assert parsed.feed_posting_id is None
    with session_factory(task_engine)() as session:
        assert session.get(models.PendingJobParseRun, pending_id).status == "COMPLETED"


def test_unknown_company_is_created_by_its_key(task_engine):
    result = parse_task.parse_job(_make_pending(task_engine, company="Nowhere Ltd"))
    with session_factory(task_engine)() as session:
        assert session.get(models.Company, ("default", result["company_id"])).name == "Nowhere Ltd"
    assert result["company_id"] == "nowhere"


def test_parse_job_without_company_leaves_company_null(task_engine):
    assert parse_task.parse_job(_make_pending(task_engine, company=""))["company_id"] is None


def test_parse_job_enqueues_evaluation_first_in_line(task_engine, evaluate_queue):
    waiting = evaluate_queue.enqueue(print, "another task")
    result = parse_task.parse_job(_make_pending(task_engine))
    queued = evaluate_queue.jobs
    assert [j.id for j in queued] == [result["evaluate_job"], waiting.id]
    assert queued[0].func_name == "app.tasks.evaluate.evaluate.evaluate_parse_results"
    assert (queued[0].meta["title"], queued[0].meta["company"]) == ("Unity Dev", "ACME")
    assert queued[0].description == "score Unity Dev at ACME"


def test_parse_job_survives_queue_outage(task_engine, monkeypatch):
    def boom():
        raise ConnectionError("redis down")

    monkeypatch.setattr(parse_task, "get_queue", boom)
    pending_id = _make_pending(task_engine)
    assert parse_task.parse_job(pending_id)["evaluate_job"] is None
    with session_factory(task_engine)() as session:
        assert session.get(models.PendingJobParseRun, pending_id).status == "COMPLETED"


def test_unparseable_job_is_marked_failed(task_engine, evaluate_queue):
    pending_id = _make_pending(task_engine, html="<html>not manual</html>")
    with pytest.raises(parse_task.JobParseError):
        parse_task.parse_job(pending_id)
    with session_factory(task_engine)() as session:
        pending = session.get(models.PendingJobParseRun, pending_id)
        assert pending.status == "FAILED" and "no manual fields" in pending.error
    assert evaluate_queue.jobs == []


def test_parse_job_is_idempotent(task_engine):
    pending_id = _make_pending(task_engine)
    parse_task.parse_job(pending_id)
    again = parse_task.parse_job(pending_id)
    assert again["evaluate_job"] is None
    with session_factory(task_engine)() as session:
        assert session.scalar(select(func.count()).select_from(models.JobParseResult)) == 1


def test_parse_job_unknown_pending_id(task_engine):
    with pytest.raises(ValueError, match="unknown pending parse run"):
        parse_task.parse_job(999)


def test_parse_job_does_not_run_llm_extractions(task_engine):
    """Interview steps and technologies are only extracted once the job is shortlisted."""
    pending_id = _make_pending(task_engine)
    result = parse_task.parse_job(pending_id)
    assert "interview_steps" not in result and "technologies" not in result
    parsed = _parsed(task_engine, pending_id)
    assert parsed.interview_steps is None and parsed.technologies is None
