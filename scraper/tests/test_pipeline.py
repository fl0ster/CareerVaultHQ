import httpx
import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import OperationalError

from careervault_scraper import db, fetch, pipeline
from careervault_scraper.catalog import sync_sources
from careervault_scraper.db import make_engine
from careervault_scraper.pipeline import run_source
from careervault_scraper.store import Posting, Run, Source
from tests.conftest import page, write_source

A = "https://jobs.example.com/a"
B = "https://jobs.example.com/b"
C = "https://jobs.example.com/c"


def _run(session, sources_dir, links, pages):
    write_source(sources_dir, "fake", links)
    sync_sources(session)
    return run_source(session, "fake", fetch_page=lambda link: pages.get(link, ""))


def test_new_postings_are_parsed_and_resolved(session, sources_dir):
    result = _run(session, sources_dir, [A], {A: page("Backend Dev", "ACME S.A.")})
    assert result.ok and result.new == 1
    posting = session.scalar(select(Posting))
    assert (posting.title, posting.company.name, posting.company_raw) == ("Backend Dev", "ACME S.A.", "ACME S.A.")
    assert posting.company_key == "acme"
    assert posting.salary["min"] == 10000 and posting.salary["currency"] == "PLN"
    assert posting.work_mode == "remote"
    assert posting.html.startswith("title:")
    source = session.get(Source, "fake")
    assert source.health == Source.HEALTH_HEALTHY and source.last_new_count == 1
    assert session.scalar(select(Run)).new_count == 1


def test_known_links_are_duplicates_and_refresh_last_seen(session, sources_dir):
    _run(session, sources_dir, [A], {A: page("Dev", "ACME")})
    first_seen = session.scalar(select(Posting)).last_seen_at
    result = run_source(session, "fake", fetch_page=lambda link: page("Dev", "ACME"))
    assert (result.new, result.duplicates) == (0, 1)
    session.expire_all()
    assert session.scalar(select(Posting)).last_seen_at >= first_seen


def test_same_offer_under_two_links_is_stored_once(session, sources_dir):
    result = _run(session, sources_dir, [A, B], {A: page("Dev ", "ACME"), B: page("dev", "Acme S.A.")})
    assert (result.new, result.duplicates) == (1, 1)


def test_unfetched_pages_are_retried_next_run(session, sources_dir):
    result = _run(session, sources_dir, [A], {})
    assert (result.new, result.unfetched) == (0, 1)
    result = run_source(session, "fake", fetch_page=lambda link: page("Dev", "ACME"))
    assert result.new == 1


def test_unparseable_page_is_kept_but_not_served(session, sources_dir):
    result = _run(session, sources_dir, [C], {C: "BROKEN"})
    assert result.new == 1
    assert session.scalar(select(Posting)).parse_error == "ValueError: no title"


def test_source_fetch_page_hook_supplies_pages(session, sources_dir):
    path = write_source(sources_dir, "fake", [A, B])
    path.write_text(
        path.read_text() + "\ndef fetch_page(url):\n"
        "    if url.endswith('/b'):\n        raise RuntimeError('walled')\n"
        "    return 'title: Dev\\ncompany: ACME\\ndescription: from the API\\n'\n"
    )
    sync_sources(session)
    result = run_source(session, "fake")
    assert (result.new, result.unfetched) == (1, 1)
    assert session.scalar(select(Posting)).description == "from the API"


def test_failing_listing_is_recorded(session, sources_dir):
    (sources_dir / "bad.py").write_text(
        "NAME='Bad'\nURL='https://x'\n"
        "def fetch_jobs():\n    raise RuntimeError('down')\n"
        "def parse_title(h): return ''\ndef parse_company(h): return ''\ndef parse_description(h): return ''\n"
    )
    sync_sources(session)
    result = run_source(session, "bad", fetch_page=lambda link: "")
    assert not result.ok and "down" in result.error
    row = session.get(Source, "bad")
    assert row.consecutive_failures == 1 and row.health == Source.HEALTH_DEGRADED


def test_postings_are_committed_as_they_are_parsed_and_no_lock_is_held(session, sources_dir, settings):
    """While a run fetches a page, earlier postings are already in the feed and another
    writer gets the database at once (no write transaction spans the fetches)."""
    seen = []
    other_engine = make_engine(settings.db)

    def fetch_page(link):
        with other_engine.connect() as other:
            if other.dialect.name == "postgresql":
                other.exec_driver_sql("SET lock_timeout = '200ms'")
            else:
                other.exec_driver_sql("PRAGMA busy_timeout = 200")
            links = list(other.execute(text("SELECT link FROM postings ORDER BY id")).scalars())
            other.execute(text("UPDATE sources SET enabled = enabled WHERE key = 'fake'"))
            other.commit()  # raises "database is locked" / a lock timeout if the run held the lock
            running = tuple(other.execute(text("SELECT status, new_count FROM runs ORDER BY id DESC LIMIT 1")).one())
        seen.append((links, running))
        return page(f"Dev {link[-1]}", "ACME")

    result = _run(session, sources_dir, [A, B, C], {})  # registers the source; nothing fetched
    result = run_source(session, "fake", fetch_page=fetch_page)
    other_engine.dispose()
    assert result.new == 3
    assert seen[-1] == ([A, B], ("running", 2))  # A and B committed (and counted) before C was fetched


def test_rate_limit_stops_fetching_until_the_next_run(session, sources_dir):
    def fetch_page(link):
        if link == B:
            raise fetch.RateLimited(link)
        return page("Dev", "ACME")

    _run(session, sources_dir, [A, B, C], {})
    result = run_source(session, "fake", fetch_page=fetch_page)
    assert result.ok and result.rate_limited
    assert (result.new, result.unfetched) == (1, 2)
    run = session.scalars(select(Run).order_by(Run.id.desc())).first()
    assert (run.status, run.new_count, run.unfetched_count) == ("finished", 1, 2)
    assert run_source(session, "fake", fetch_page=lambda link: page(f"Dev {link}", "ACME")).new == 2


def test_source_hook_http_429_counts_as_rate_limited(session, sources_dir):
    path = write_source(sources_dir, "fake", [A, B])
    path.write_text(
        path.read_text() + "\nimport httpx\ndef fetch_page(url):\n"
        "    raise httpx.HTTPStatusError('429', request=httpx.Request('GET', url), response=httpx.Response(429))\n"
    )
    sync_sources(session)
    result = run_source(session, "fake")
    assert result.rate_limited and result.unfetched == 2


def test_fetch_page_raises_rate_limited_on_429(monkeypatch):
    transport = httpx.MockTransport(lambda request: httpx.Response(429 if "busy" in str(request.url) else 404))
    monkeypatch.setattr(fetch, "_client", lambda: httpx.Client(transport=transport))
    assert fetch.fetch_page("https://jobs.example.com/missing") == ""
    with pytest.raises(fetch.RateLimited):
        fetch.fetch_page("https://jobs.example.com/busy")


def test_a_posting_that_cannot_be_stored_does_not_fail_the_run(session, sources_dir, monkeypatch):
    real = pipeline.company_for

    def company_for(session, name):
        if name == "Broken":
            raise OperationalError("INSERT", {}, Exception("database is locked"))
        return real(session, name)

    monkeypatch.setattr(pipeline, "company_for", company_for)
    result = _run(session, sources_dir, [A, B], {A: page("Dev", "Broken"), B: page("Dev", "ACME")})
    assert result.ok and (result.new, result.unfetched) == (1, 1)
    assert session.scalar(select(Posting)).link == B


def test_init_db_fails_runs_interrupted_by_a_restart(session, sources_dir):
    _run(session, sources_dir, [], {})
    session.add(Run(source_key="fake"))
    session.commit()
    db.init_db()
    session.expire_all()
    run = session.scalars(select(Run).order_by(Run.id.desc())).first()
    assert run.status == "failed" and "interrupted" in run.error
