import sqlite3

import httpx
import pytest
from careervault_jobsources import fetch
from sqlalchemy import select

from careervault_scraper import db
from careervault_scraper.catalog import sync_sources
from careervault_scraper.pipeline import run_source
from careervault_scraper.store import Run, Source
from tests.conftest import write_source

A = "https://jobs.example.com/a"
B = "https://jobs.example.com/b"
C = "https://jobs.example.com/c"


def _run(session, sources_dir, links, pages):
    write_source(sources_dir, "fake", links)
    sync_sources(session)
    return run_source(session, "fake", fetch_page=lambda link: pages.get(link, ""))


def test_new_pages_are_pushed_raw(session, sources_dir, repo):
    result = _run(session, sources_dir, [A], {A: "<html>a</html>"})
    assert result.ok and result.new == 1
    assert repo.pages == {A: "<html>a</html>"}
    source = session.get(Source, "fake")
    assert source.health == Source.HEALTH_HEALTHY and source.last_new_count == 1
    assert session.scalar(select(Run)).new_count == 1


def test_links_the_repository_has_are_not_fetched_again(session, sources_dir, repo):
    _run(session, sources_dir, [A], {A: "a"})
    fetched = []
    result = run_source(session, "fake", fetch_page=lambda link: fetched.append(link) or "a")
    assert (result.new, result.duplicates) == (0, 1) and fetched == []


def test_duplicate_offers_are_counted(session, sources_dir, repo):
    repo.duplicate_html.add("same")
    result = _run(session, sources_dir, [A, B], {A: "first", B: "same"})
    assert (result.new, result.duplicates) == (1, 1)


def test_unfetched_pages_are_retried_next_run(session, sources_dir):
    result = _run(session, sources_dir, [A], {})
    assert (result.new, result.unfetched) == (0, 1)
    assert run_source(session, "fake", fetch_page=lambda link: "a").new == 1


def test_source_fetch_page_hook_supplies_pages(session, sources_dir, repo):
    path = write_source(sources_dir, "fake", [A, B])
    path.write_text(
        path.read_text() + "\ndef fetch_page(url):\n"
        "    if url.endswith('/b'):\n        raise RuntimeError('walled')\n"
        "    return 'from the API'\n"
    )
    sync_sources(session)
    result = run_source(session, "fake")
    assert (result.new, result.unfetched) == (1, 1)
    assert repo.pages == {A: "from the API"}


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


def test_unreachable_repository_fails_the_run(session, sources_dir, repo):
    repo.down = True
    result = _run(session, sources_dir, [A], {A: "a"})
    assert not result.ok and "ConnectError" in result.error
    assert session.scalar(select(Run)).status == "failed"


def test_rejected_token_fails_the_run(session, sources_dir, settings, monkeypatch):
    monkeypatch.setattr(settings, "ingest_token", "wrong")
    result = _run(session, sources_dir, [A], {A: "a"})
    assert not result.ok and "401" in result.error


def test_a_page_that_cannot_be_pushed_is_retried(session, sources_dir, repo):
    repo.failing_html.add("broken")
    result = _run(session, sources_dir, [A, B], {A: "broken", B: "fine"})
    assert result.ok and (result.new, result.unfetched) == (1, 1)
    assert list(repo.pages) == [B]


def _db_path(settings) -> str:
    return settings.db.removeprefix("sqlite:///")


def test_run_progress_is_committed_and_no_lock_is_held(session, sources_dir, settings):
    """While a run fetches a page, its counts so far are committed and another writer gets
    the database at once (no write transaction spans the fetches)."""
    seen = []

    def fetch_page(link):
        other = sqlite3.connect(_db_path(settings), timeout=0.2)
        try:
            other.execute("UPDATE sources SET enabled = enabled WHERE key = 'fake'")
            other.commit()  # raises "database is locked" if the run held the lock
            running = other.execute("SELECT status, new_count FROM runs ORDER BY id DESC LIMIT 1").fetchone()
        finally:
            other.close()
        seen.append(running)
        return f"page {link}"

    result = _run(session, sources_dir, [A, B, C], {})  # registers the source; nothing fetched
    result = run_source(session, "fake", fetch_page=fetch_page)
    assert result.new == 3
    assert seen[-1] == ("running", 2)  # A and B pushed (and counted) before C was fetched


def test_rate_limit_stops_fetching_until_the_next_run(session, sources_dir):
    def fetch_page(link):
        if link == B:
            raise fetch.RateLimited(link)
        return "page"

    _run(session, sources_dir, [A, B, C], {})
    result = run_source(session, "fake", fetch_page=fetch_page)
    assert result.ok and result.rate_limited
    assert (result.new, result.unfetched) == (1, 2)
    run = session.scalars(select(Run).order_by(Run.id.desc())).first()
    assert (run.status, run.new_count, run.unfetched_count) == ("finished", 1, 2)
    assert run_source(session, "fake", fetch_page=lambda link: f"page {link}").new == 2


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


def test_init_db_fails_runs_interrupted_by_a_restart(session, sources_dir):
    _run(session, sources_dir, [], {})
    session.add(Run(source_key="fake"))
    session.commit()
    db.init_db()
    session.expire_all()
    run = session.scalars(select(Run).order_by(Run.id.desc())).first()
    assert run.status == "failed" and "interrupted" in run.error


def test_sync_marks_removed_modules(session, sources_dir):
    path = write_source(sources_dir, "gone")
    sync_sources(session)
    assert session.get(Source, "gone").module_error is None
    path.unlink()
    sync_sources(session)
    row = session.get(Source, "gone")
    assert row.module_error == Source.MODULE_MISSING
    assert row.health == Source.HEALTH_BROKEN
