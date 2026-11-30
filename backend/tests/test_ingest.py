"""``app.tasks.ingest``: syncing the job feed into jobs, parse results and the company mirror."""

import importlib
from datetime import timedelta

import pytest
from fakeredis import FakeStrictRedis
from rq import Queue
from sqlalchemy import func, select

from app import models
from app.config import get_settings
from app.db import init_db, session_factory
from app.integrations.scraper import ScraperError
from app.integrations.scraper.models import Capabilities, Enrichment
from tests.fake_scraper import NOW, FakeScraper

ingest = importlib.import_module("app.tasks.ingest")
parse_task = importlib.import_module("app.tasks.parse.parse")


@pytest.fixture
def queue(monkeypatch):
    q = Queue("jobs", connection=FakeStrictRedis())
    monkeypatch.setattr(parse_task, "get_queue", lambda: q)
    return q


@pytest.fixture
def task_engine(engine, monkeypatch, queue):
    monkeypatch.setattr(ingest, "init_db", lambda: init_db(engine))
    monkeypatch.setattr(ingest, "session_factory", lambda: session_factory(engine))
    monkeypatch.setenv("FEED_PAGE_SIZE", "2")
    monkeypatch.setenv("SCRAPER_URL", "http://scraper:8100")
    get_settings.cache_clear()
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
        assert s.scalar(select(func.count()).select_from(models.Company)) == 1  # one canonical ACME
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
        assert s.get(models.FeedState, "postings:skillshot").cursor == 3
    assert _count(task_engine, models.Job) == 2


def test_pages_through_more_than_one_page(task_engine, scraper):
    for _ in range(5):
        scraper.add_posting()
    assert ingest.ingest_postings(scraper)["new"] == 5
    assert len([c for c in scraper.calls if c[0] == "postings" and c[1][1] == ("skillshot",)]) == 3  # page size 2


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
        assert s.get(models.FeedState, "postings:skillshot").truncated_at is not None


def test_evaluations_are_queued_newest_first(task_engine, scraper, queue):
    old = scraper.add_posting(first_seen_at=NOW - timedelta(days=3))
    new = scraper.add_posting(first_seen_at=NOW)
    mid = scraper.add_posting("other", first_seen_at=NOW - timedelta(days=1))
    ingest.ingest_postings(scraper)
    with _session(task_engine) as s:
        by_posting = {r.id: r.feed_posting_id for r in s.scalars(select(models.JobParseResult))}
    order = [by_posting[job.args[0][0]] for job in queue.jobs]
    assert order == [new.id, mid.id, old.id]


def test_scraper_failure_is_recorded_and_raised(task_engine, scraper):
    scraper.down = True
    with pytest.raises(ScraperError):
        ingest.ingest_postings(scraper)
    with _session(task_engine) as s:
        assert "unreachable" in s.get(models.FeedState, models.FeedState.ORIGIN).last_error
        assert s.scalar(select(models.ScrapeRun)).status == "failed"
    scraper.down = False
    ingest.ingest_postings(scraper)
    with _session(task_engine) as s:
        assert s.get(models.FeedState, models.FeedState.ORIGIN).last_error is None


def test_companies_feed_updates_the_mirror_and_keeps_user_fields(task_engine, scraper):
    scraper.add_posting(company="Techland")
    ingest.ingest_postings(scraper)
    with _session(task_engine) as s:
        company = s.scalar(select(models.Company))
        company.tag = "favourite"
        s.commit()
    scraper.add_company("Techland", "Techlnad")
    ingest.ingest_postings(scraper)
    with _session(task_engine) as s:
        company = s.scalar(select(models.Company))
        assert company.tag == "favourite"
        assert sorted(a.alias for a in company.aliases) == ["Techland", "Techlnad"]


def test_switching_scraper_resets_cursors_and_relinks(task_engine, scraper, monkeypatch):
    scraper.add_posting(company="ACME")
    ingest.ingest_postings(scraper)

    monkeypatch.setenv("SCRAPER_URL", "https://managed.example")
    get_settings.cache_clear()
    managed = FakeScraper()
    managed.add_source("skillshot")
    managed.add_company("Other Co")  # different ids on the new service
    managed.add_posting(company="ACME")  # same link as before
    result = ingest.ingest_postings(managed)

    assert result["reset"] is True and result["new"] == 0 and result["duplicates"] == 1
    with _session(task_engine) as s:
        acme = s.scalar(select(models.Company).where(models.Company.normalized_name == "acme"))
        assert acme.feed_id == managed.company_list[1].id  # re-linked by name
        assert s.scalar(select(models.JobParseResult)).feed_posting_id is None  # old service's id dropped
        assert s.get(models.FeedState, models.FeedState.ORIGIN).value == "https://managed.example"


def test_scrape_runs_sources_waits_and_syncs(task_engine, scraper, monkeypatch):
    monkeypatch.setattr(ingest, "RUN_POLL_SECONDS", 0)
    monkeypatch.setattr(ingest, "session_factory", lambda: session_factory(task_engine))
    scraper.add_posting()
    result = ingest.scrape("skillshot", scraper)
    assert ("run", "skillshot") in scraper.calls and ("run", "other") not in scraper.calls
    assert result["new"] == 1

    with pytest.raises(ValueError, match="not available"):
        ingest.scrape("nope", scraper)


def test_scrape_all_runs_subscribed_sources(task_engine, scraper, monkeypatch):
    monkeypatch.setattr(ingest, "RUN_POLL_SECONDS", 0)
    ingest.scrape(None, scraper)
    assert {arg for name, arg in scraper.calls if name == "run"} == {"skillshot", "other"}


def test_scrape_without_run_now_only_syncs(task_engine, scraper):
    scraper.capabilities = Capabilities(run_now=False)
    scraper.add_posting()
    assert ingest.scrape("skillshot", scraper)["new"] == 1
    assert all(name != "run" for name, _ in scraper.calls)
