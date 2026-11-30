from datetime import UTC, datetime, timedelta

from careervault_scraper.catalog import sync_sources
from careervault_scraper.companies import resolve_company
from careervault_scraper.feed import companies_page, postings_page, prune
from careervault_scraper.store import Posting
from tests.conftest import write_source

NOW = datetime(2026, 11, 30, tzinfo=UTC)


def _posting(session, n, *, source="fake", days_ago=0, parse_error=None):
    seen = NOW - timedelta(days=days_ago)
    p = Posting(
        source_key=source,
        link=f"https://jobs.example.com/{source}/{n}",
        title=f"Job {n}",
        parse_error=parse_error,
        first_seen_at=seen,
        last_seen_at=seen,
    )
    session.add(p)
    session.commit()
    return p


def _setup(session, sources_dir):
    write_source(sources_dir, "fake")
    write_source(sources_dir, "other")
    sync_sources(session)


def test_pages_resume_from_cursor(session, sources_dir):
    _setup(session, sources_dir)
    ids = [_posting(session, n).id for n in range(5)]
    first = postings_page(session, after=0, limit=2)
    assert [p.id for p in first.items] == ids[:2] and first.next_cursor == ids[1]
    rest = postings_page(session, after=first.next_cursor, limit=10)
    assert [p.id for p in rest.items] == ids[2:]
    idle = postings_page(session, after=rest.next_cursor, limit=10)
    assert idle.items == [] and idle.next_cursor == rest.next_cursor
    # New postings appear after the cursor; nothing already seen comes back.
    new = _posting(session, 9)
    assert [p.id for p in postings_page(session, after=idle.next_cursor, limit=10).items] == [new.id]


def test_source_filter_and_unparsed_are_skipped(session, sources_dir):
    _setup(session, sources_dir)
    a = _posting(session, 1)
    _posting(session, 2, source="other")
    _posting(session, 3, parse_error="boom")
    assert [p.id for p in postings_page(session, after=0, limit=10, sources=["fake"]).items] == [a.id]
    unfiltered = postings_page(session, after=0, limit=10)
    assert len(unfiltered.items) == 2


def test_prune_by_last_seen_and_truncated(session, sources_dir):
    _setup(session, sources_dir)
    old = _posting(session, 1, days_ago=40)
    fresh = _posting(session, 2, days_ago=5)
    assert prune(session, 30, now=NOW) == 1
    page = postings_page(session, after=0, limit=10)
    assert [p.id for p in page.items] == [fresh.id]
    assert page.truncated  # the cursor 0 predates a pruned posting
    assert not postings_page(session, after=old.id, limit=10).truncated
    assert prune(session, 30, now=NOW) == 0


def test_ids_are_never_reused_after_pruning_the_newest(session, sources_dir):
    _setup(session, sources_dir)
    newest = _posting(session, 1, days_ago=40)
    prune(session, 30, now=NOW)
    assert _posting(session, 2).id > newest.id


def test_companies_mirror_feed(session):
    acme = resolve_company(session, "ACME").company
    globex = resolve_company(session, "Globex").company
    session.commit()
    first = companies_page(session, after=0, limit=10)
    assert [c.id for c in first.items] == [acme.id, globex.id]
    resolve_company(session, "Acmee")  # new (fuzzy) alias moves ACME to the end
    session.commit()
    later = companies_page(session, after=first.next_cursor, limit=10)
    assert [c.id for c in later.items] == [acme.id]
    assert [a.alias for a in later.items[0].aliases] == ["ACME", "Acmee"]
