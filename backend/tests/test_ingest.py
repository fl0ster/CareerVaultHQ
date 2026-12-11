"""``app.tasks.ingest``: syncing the job feed into jobs, parse results and the company mirror."""

import importlib
from datetime import timedelta

import pytest
from fakeredis import FakeStrictRedis
from rq import Queue
from sqlalchemy import func, select

from app import models
from app.config import get_settings
from app.db import session_factory
from app.integrations.scraper import ScraperError
from app.integrations.scraper.models import Enrichment
from app.queue import feed_queue_for
from app.services.job_categories import save_selection
from tests.fake_scraper import NOW, FakeScraper

ingest = importlib.import_module("app.tasks.ingest")
parse_task = importlib.import_module("app.tasks.parse.parse")


@pytest.fixture
def queue(monkeypatch):
    q = Queue("jobs", connection=FakeStrictRedis())
    monkeypatch.setattr(parse_task, "get_queue", lambda: q)
    return q


def _select(engine, categories):
    with session_factory(engine)() as s:
        save_selection(s, categories)


@pytest.fixture
def task_engine(engine, monkeypatch, queue):
    monkeypatch.setattr(ingest, "session_factory", lambda: session_factory(engine))
    monkeypatch.setenv("FEED_PAGE_SIZE", "2")
    monkeypatch.setenv("SCRAPER_URL", "http://scraper:8100")
    get_settings.cache_clear()
    _select(engine, ["other"])  # the category of FakeScraper.add_posting
    yield engine
    get_settings.cache_clear()


@pytest.fixture
def scraper():
    s = FakeScraper()
    s.add_source("skillshot")
    s.add_source("other")
    return s


def _session(engine):
    return session_factory(engine)()


def _count(engine, model):
    with _session(engine) as s:
        return s.scalar(select(func.count()).select_from(model))


def test_sync_creates_parsed_jobs_with_companies(task_engine, scraper):
    first = scraper.add_posting(
        title="Backend Dev",
        company="ACME S.A.",
        salary={"min": 1.0, "max": 2.0, "currency": "PLN"},
        work_mode="remote",
        enrichment=Enrichment(technologies=[{"name": "Go", "key": "go"}], interview_steps=[]),
    )
    scraper.add_posting(company=None)
    scraper.add_posting("other", company="ACME S.A.")

    result = ingest.ingest_postings(scraper)

    assert (result["count"], result["new"], result["duplicates"]) == (3, 3, 0)
    assert result["sources"]["skillshot"] == {"read": 2, "new": 2, "duplicates": 0}
    with _session(task_engine) as s:
        parsed = s.scalar(select(models.JobParseResult).where(models.JobParseResult.feed_posting_id == first.id))
        assert (parsed.title, parsed.company.name, parsed.work_mode) == ("Backend Dev", "ACME S.A.", "remote")
        assert parsed.salary["currency"] == "PLN"
        assert parsed.technologies == [{"name": "Go", "key": "go"}] and parsed.interview_steps == []
        assert parsed.job.source.key == "skillshot" and parsed.job.html is None
        assert parsed.job.scrape_run_id == result["scrape_run_id"]
        assert parsed.company_id == "acme"
        assert s.scalar(select(func.count()).select_from(models.Company)) == 1  # one ACME
        run = s.get(models.ScrapeRun, result["scrape_run_id"])
        assert (run.status, run.new_count) == ("finished", 3)


def test_cursors_resume_and_known_links_are_skipped(task_engine, scraper):
    scraper.add_posting()
    ingest.ingest_postings(scraper)
    assert ingest.ingest_postings(scraper)["new"] == 0  # nothing new after the cursor
    scraper.add_posting()
    scraper.add_posting(link="https://skillshot.example/jobs/1")  # a link already known
    result = ingest.ingest_postings(scraper)
    assert (result["new"], result["duplicates"]) == (1, 1)
    with _session(task_engine) as s:
        assert s.get(models.FeedState, ("default", "postings:skillshot|other")).cursor == 3
    assert _count(task_engine, models.Job) == 2


def test_pages_through_more_than_one_page(task_engine, scraper):
    for _ in range(5):
        scraper.add_posting()
    assert ingest.ingest_postings(scraper)["new"] == 5
    pages = [c for c in scraper.calls if c[0] == "postings_by_category" and c[1][2] == ("skillshot",)]
    assert len(pages) == 3  # page size 2


def test_unsubscribed_sources_are_skipped_and_backfill_when_subscribed(task_engine, scraper):
    scraper.add_posting("other")
    ingest.ingest_postings(scraper)
    with _session(task_engine) as s:
        s.scalar(select(models.ScrapeSource).where(models.ScrapeSource.key == "other")).enabled = False
        s.commit()
    scraper.add_posting("other")
    assert ingest.ingest_postings(scraper)["new"] == 0
    with _session(task_engine) as s:
        s.scalar(select(models.ScrapeSource).where(models.ScrapeSource.key == "other")).enabled = True
        s.commit()
    assert ingest.ingest_postings(scraper)["new"] == 1  # picks up where its cursor stopped


def test_truncated_feed_is_recorded(task_engine, scraper):
    scraper.add_posting()
    scraper.pruned_through = 5
    ingest.ingest_postings(scraper)
    with _session(task_engine) as s:
        assert s.get(models.FeedState, ("default", "postings:skillshot|other")).truncated_at is not None


def test_evaluations_are_queued_newest_first_on_the_feed_queue(task_engine, scraper, queue):
    old = scraper.add_posting(first_seen_at=NOW - timedelta(days=3))
    new = scraper.add_posting(first_seen_at=NOW, title="Data Engineer", company="Globex")
    mid = scraper.add_posting("other", first_seen_at=NOW - timedelta(days=1))
    ingest.ingest_postings(scraper)
    with _session(task_engine) as s:
        by_posting = {r.id: r.feed_posting_id for r in s.scalars(select(models.JobParseResult))}
    feed = feed_queue_for(queue)
    assert queue.jobs == []  # nothing waits ahead of a CV or any other task
    order = [by_posting[job.args[0]] for job in feed.jobs]
    assert order == [new.id, mid.id, old.id]
    first = feed.jobs[0]
    assert first.func_name == "app.tasks.evaluate.evaluate.evaluate_feed_job"
    assert (first.meta["title"], first.meta["company"]) == ("Data Engineer", "Globex")


def test_scraper_failure_is_recorded_and_raised(task_engine, scraper):
    scraper.down = True
    with pytest.raises(ScraperError):
        ingest.ingest_postings(scraper)
    with _session(task_engine) as s:
        assert "unreachable" in s.get(models.FeedState, ("default", models.FeedState.ORIGIN)).last_error
        assert s.scalar(select(models.ScrapeRun)).status == "failed"
    scraper.down = False
    ingest.ingest_postings(scraper)
    with _session(task_engine) as s:
        assert s.get(models.FeedState, ("default", models.FeedState.ORIGIN)).last_error is None


def test_switching_scraper_keeps_companies_and_tags(task_engine, scraper, monkeypatch):
    """Company ids are derived from the name, so another scraper names the same rows."""
    scraper.add_posting(company="ACME Sp. z o.o.")
    ingest.ingest_postings(scraper)
    with _session(task_engine) as s:
        s.get(models.Company, ("default", "acme")).tag = "favourite"
        s.commit()

    monkeypatch.setenv("SCRAPER_URL", "https://managed.example")
    get_settings.cache_clear()
    managed = FakeScraper()
    managed.add_source("skillshot")
    managed.add_posting(company="Acme S.A.", link="https://managed.example/jobs/1")
    result = ingest.ingest_postings(managed)

    assert result["reset"] is True and result["new"] == 1
    with _session(task_engine) as s:
        assert s.scalar(select(func.count()).select_from(models.Company)) == 1
        acme = s.get(models.Company, ("default", "acme"))
        assert acme.tag == "favourite" and len(acme.parse_results) == 2
        assert s.get(models.FeedState, ("default", models.FeedState.ORIGIN)).value == "https://managed.example"


def test_nothing_is_ingested_before_categories_are_chosen(task_engine, scraper):
    for selection in (None, []):  # never chosen, then skipped
        with _session(task_engine) as s:
            s.scalar(select(models.JobCategorySettings)).selected = selection
            s.commit()
        scraper.add_posting()
        result = ingest.ingest_postings(scraper)
        assert result["skipped"] == "no job categories selected" and result["new"] == 0
    assert not [c for c in scraper.calls if c[0].startswith("postings")]
    assert _count(task_engine, models.Job) == 0
    with _session(task_engine) as s:
        assert s.scalar(select(models.ScrapeRun.status)) == "finished"
        assert s.get(models.FeedState, ("default", models.FeedState.ORIGIN)).last_error is None


def test_only_selected_categories_are_ingested_and_evaluated(task_engine, scraper, queue):
    _select(task_engine, ["engineering", "data"])
    dev = scraper.add_posting(role_category="engineering")
    scraper.add_posting(role_category="sales")
    analyst = scraper.add_posting("other", role_category="data")

    result = ingest.ingest_postings(scraper)

    assert result["categories"] == ["engineering", "data"]
    assert result["new"] == 2 and result["sources"]["skillshot"] == {"read": 1, "new": 1, "duplicates": 0}
    with _session(task_engine) as s:
        stored = set(s.scalars(select(models.JobParseResult.feed_posting_id)))
        assert stored == {dev.id, analyst.id}
        assert s.get(models.FeedState, ("default", "postings:skillshot|engineering")).cursor == dev.id
        assert s.get(models.FeedState, ("default", "postings:other|data")).cursor == analyst.id
    assert len(feed_queue_for(queue).jobs) == 2


def test_a_newly_selected_category_backfills(task_engine, scraper):
    _select(task_engine, ["engineering"])
    scraper.add_posting(role_category="engineering")
    design = scraper.add_posting(role_category="design")
    assert ingest.ingest_postings(scraper)["new"] == 1

    _select(task_engine, ["engineering", "design"])
    result = ingest.ingest_postings(scraper)

    assert result["new"] == 1  # the older design posting, nothing re-read for engineering
    assert result["duplicates"] == 0
    with _session(task_engine) as s:
        assert s.scalar(select(models.JobParseResult).where(models.JobParseResult.feed_posting_id == design.id))
