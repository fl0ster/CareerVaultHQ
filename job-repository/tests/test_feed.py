from datetime import UTC, datetime, timedelta
from threading import Event

from careervault_job_repository import db
from careervault_job_repository.feed import category_counts, postings_page, prune, run_pruner
from careervault_job_repository.store import Posting, Source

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
    session.add_all([Source(key="fake", name="Fake"), Source(key="other", name="Other")])
    session.commit()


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


def test_prune_works_in_batches(session, sources_dir):
    _setup(session, sources_dir)
    old = [_posting(session, i, days_ago=40) for i in range(5)]
    fresh = _posting(session, 9, days_ago=5)
    assert prune(session, 30, now=NOW, batch=2) == 5
    assert [p.id for p in postings_page(session, after=0, limit=10).items] == [fresh.id]
    assert not postings_page(session, after=old[-1].id, limit=10).truncated


def test_pruner_prunes_at_start_and_stops(session, sources_dir):
    _setup(session, sources_dir)
    _posting(session, 1, days_ago=40)
    stop = Event()
    stop.set()  # one pass, then return
    run_pruner(db.session_factory(), 30, stop)
    session.expire_all()
    assert postings_page(session, after=0, limit=10).items == []


def test_ids_are_never_reused_after_pruning_the_newest(session, sources_dir):
    _setup(session, sources_dir)
    newest = _posting(session, 1, days_ago=40)
    prune(session, 30, now=NOW)
    assert _posting(session, 2).id > newest.id


def test_category_filter_and_counts(session, sources_dir):
    _setup(session, sources_dir)
    qa = _posting(session, 1)
    qa.role_category = "qa"
    eng = _posting(session, 2, source="other")
    eng.role_category = "engineering"
    broken = _posting(session, 3, parse_error="boom")
    broken.role_category = "qa"
    session.commit()
    assert [p.id for p in postings_page(session, after=0, limit=10, categories=["qa"]).items] == [qa.id]
    both = postings_page(session, after=0, limit=10, categories=["qa", "engineering"])
    assert [p.id for p in both.items] == [qa.id, eng.id]
    assert postings_page(session, after=0, limit=10, categories=["qa"], sources=["other"]).items == []
    idle = postings_page(session, after=qa.id, limit=10, categories=["qa"])
    assert idle.items == [] and idle.next_cursor == qa.id  # a filtered cursor only moves with its own postings
    assert category_counts(session) == {"qa": 1, "engineering": 1}
