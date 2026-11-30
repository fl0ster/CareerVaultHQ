"""``parse_job``: hand-entered jobs (feed jobs arrive parsed, see ``test_ingest``)."""

import importlib

import pytest
from fakeredis import FakeStrictRedis
from rq import Queue
from sqlalchemy import func, select

from app import models
from app.db import init_db, session_factory
from app.services.sources import manual_source
from app.tasks.parse import manual
from tests.conftest import add_company
from tests.fake_scraper import FakeScraper

parse_task = importlib.import_module("app.tasks.parse.parse")

DESCRIPTION = "We need a Unity dev. Wynagrodzenie 10 000 - 12 000 PLN brutto. Praca zdalna."


@pytest.fixture
def evaluate_queue(monkeypatch):
    queue = Queue("jobs", connection=FakeStrictRedis())
    monkeypatch.setattr(parse_task, "get_queue", lambda: queue)
    return queue


@pytest.fixture
def task_engine(engine, monkeypatch, evaluate_queue):
    monkeypatch.setattr(parse_task, "init_db", lambda: init_db(engine))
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


def test_parse_job_stores_fields_salary_work_mode_and_feed_company(task_engine):
    scraper = FakeScraper()
    pending_id = _make_pending(task_engine)

    result = parse_task.parse_job(pending_id, scraper)

    assert result["title"] == "Unity Dev" and result["company"] == "ACME"
    assert result["company_match"] == "feed"
    assert ("resolve_company", "ACME") in scraper.calls
    parsed = _parsed(task_engine, pending_id)
    assert parsed.title == "Unity Dev" and parsed.description == DESCRIPTION
    assert (parsed.salary["min"], parsed.salary["max"], parsed.salary["currency"]) == (10000, 12000, "PLN")
    assert parsed.work_mode == "remote"
    assert parsed.feed_posting_id is None
    with session_factory(task_engine)() as session:
        company = session.get(models.Company, parsed.company_id)
        assert (company.name, company.feed_id) == ("ACME", scraper.company_list[0].id)
        assert session.get(models.PendingJobParseRun, pending_id).status == "COMPLETED"


def test_unreachable_scraper_falls_back_to_local_company(task_engine):
    with session_factory(task_engine)() as session:
        acme = add_company(session, "ACME Corp")
        session.commit()
    known = _make_pending(task_engine, title="A", company="ACME corp.")
    unknown = _make_pending(task_engine, title="B", company="Nowhere Ltd")

    assert parse_task.parse_job(known, FakeScraper(down=True))["company_id"] == acme.id
    result = parse_task.parse_job(unknown, FakeScraper(down=True))
    assert result["company_match"] == "local"
    with session_factory(task_engine)() as session:
        assert session.get(models.Company, result["company_id"]).feed_id is None


def test_parse_job_without_company_leaves_company_null(task_engine):
    scraper = FakeScraper()
    pending_id = _make_pending(task_engine, company="")
    assert parse_task.parse_job(pending_id, scraper)["company_id"] is None
    assert scraper.calls == []


def test_parse_job_enqueues_evaluation_first_in_line(task_engine, evaluate_queue):
    waiting = evaluate_queue.enqueue(print, "another task")
    result = parse_task.parse_job(_make_pending(task_engine), FakeScraper())
    queued = evaluate_queue.jobs
    assert [j.id for j in queued] == [result["evaluate_job"], waiting.id]
    assert queued[0].func_name == "app.tasks.evaluate.evaluate.evaluate_parse_results"


def test_parse_job_survives_queue_outage(task_engine, monkeypatch):
    def boom():
        raise ConnectionError("redis down")

    monkeypatch.setattr(parse_task, "get_queue", boom)
    pending_id = _make_pending(task_engine)
    assert parse_task.parse_job(pending_id, FakeScraper())["evaluate_job"] is None
    with session_factory(task_engine)() as session:
        assert session.get(models.PendingJobParseRun, pending_id).status == "COMPLETED"


def test_unparseable_job_is_marked_failed(task_engine, evaluate_queue):
    pending_id = _make_pending(task_engine, html="<html>not manual</html>")
    with pytest.raises(parse_task.JobParseError):
        parse_task.parse_job(pending_id, FakeScraper())
    with session_factory(task_engine)() as session:
        pending = session.get(models.PendingJobParseRun, pending_id)
        assert pending.status == "FAILED" and "no manual fields" in pending.error
    assert evaluate_queue.jobs == []


def test_parse_job_is_idempotent(task_engine):
    pending_id = _make_pending(task_engine)
    parse_task.parse_job(pending_id, FakeScraper())
    again = parse_task.parse_job(pending_id, FakeScraper())
    assert again["evaluate_job"] is None
    with session_factory(task_engine)() as session:
        assert session.scalar(select(func.count()).select_from(models.JobParseResult)) == 1


def test_parse_job_unknown_pending_id(task_engine):
    with pytest.raises(ValueError, match="unknown pending parse run"):
        parse_task.parse_job(999)


def test_parse_job_does_not_run_llm_extractions(task_engine):
    """Interview steps and technologies are only extracted once the job is shortlisted."""
    pending_id = _make_pending(task_engine)
    result = parse_task.parse_job(pending_id, FakeScraper())
    assert "interview_steps" not in result and "technologies" not in result
    parsed = _parsed(task_engine, pending_id)
    assert parsed.interview_steps is None and parsed.technologies is None
