from sqlalchemy import select

from careervault_scraper.catalog import sync_sources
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
