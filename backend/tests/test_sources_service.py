from datetime import UTC, datetime

import pytest

from app import models
from app.integrations.scraper.models import FeedSource
from app.services import sources as service
from tests.conftest import ensure_source

RUN = datetime(2026, 11, 30, 10, tzinfo=UTC)


def _feed(key, **fields):
    return FeedSource(key=key, name=fields.pop("name", key.title()), health=fields.pop("health", "healthy"), **fields)


def test_sync_mirrors_feed_sources(db_session):
    rows = service.sync_sources(
        db_session,
        [
            _feed("beta", url="https://beta.example", last_run_at=RUN, last_new_count=3, interval_seconds=3600),
            _feed("alpha"),
        ],
    )
    assert [r.key for r in rows] == ["alpha", "beta"]
    beta = rows[1]
    assert (beta.name, beta.url, beta.health, beta.last_new_count, beta.interval_seconds) == (
        "Beta",
        "https://beta.example",
        "healthy",
        3,
        3600,
    )
    assert beta.enabled is True and beta.module_error is None


def test_sync_keeps_subscription_and_marks_sources_gone_from_feed(db_session):
    service.sync_sources(db_session, [_feed("alpha"), _feed("beta")])
    service.get_source(db_session, "alpha").enabled = False
    db_session.commit()

    service.sync_sources(db_session, [_feed("alpha", health="failing", last_error="boom")])
    alpha, beta = service.get_source(db_session, "alpha"), service.get_source(db_session, "beta")
    assert alpha.enabled is False and alpha.health == "failing" and alpha.last_error == "boom"
    assert beta.module_error == models.ScrapeSource.NOT_IN_FEED and beta.health == "broken"

    service.sync_sources(db_session, [_feed("alpha"), _feed("beta")])  # offered again
    assert service.get_source(db_session, "beta").module_error is None


def test_subscribed_sources_are_enabled_offered_and_not_manual(db_session):
    service.sync_sources(
        db_session, [_feed("c"), _feed("a"), _feed("off"), _feed("gone"), _feed("broken", module_error="x")]
    )
    service.get_source(db_session, "off").enabled = False
    service.manual_source(db_session)
    db_session.commit()
    service.sync_sources(db_session, [_feed("c"), _feed("a"), _feed("off"), _feed("broken", module_error="x")])
    # A source with a module problem stays subscribed: its old postings are still in the feed.
    assert [r.key for r in service.subscribed_sources(db_session)] == ["a", "broken", "c"]


def test_manual_source_is_created_once_and_never_synced_away(db_session):
    manual = service.manual_source(db_session)
    assert service.manual_source(db_session).id == manual.id
    assert manual.enabled is False
    service.sync_sources(db_session, [])
    assert service.get_source(db_session, "manual").module_error is None
    assert not service.is_feed_source(manual)


# --- source_relevance --------------------------------------------------------------------


def _call() -> models.OpenRouterCall:
    return models.OpenRouterCall(source="t", kind="decision", model="m", input={})


def test_source_relevance_uses_only_the_latest_profile(db_session):
    a = ensure_source(db_session, "a")
    b = ensure_source(db_session, "b")
    c = ensure_source(db_session, "c")  # has jobs but none evaluated
    ensure_source(db_session, "d")  # has no jobs at all
    old = models.CandidateProfile(content="old")
    new = models.CandidateProfile(content="new")
    db_session.add_all([old, new])
    db_session.flush()

    def job(source, i, scores: dict[models.CandidateProfile, float] | None = None):
        j = models.Job(link=f"https://{source.key}.example/{i}", source=source)
        parsed = models.JobParseResult(job=j, title=f"{source.key} {i}")
        db_session.add_all([j, parsed])
        for profile, p in (scores or {}).items():
            db_session.add(
                models.JobEvaluation(
                    job_parse_result=parsed,
                    candidate_profile=profile,
                    match_probability=p,
                    openrouter_call=_call(),
                )
            )

    job(a, 1, {new: 0.9, old: 0.1})
    job(a, 2, {new: 0.3, old: 0.1})
    job(a, 3, {old: 0.1})  # not scored against the new profile
    job(a, 4)  # not even parsed... well, parsed but never evaluated
    job(b, 1, {new: 0.5})
    job(c, 1)
    db_session.commit()

    rel = service.source_relevance(db_session)

    assert rel[a.id] == service.Relevance(job_count=4, evaluated_count=2, avg_match=pytest.approx(0.6), good_match_share=0.5)
    assert rel[b.id] == service.Relevance(job_count=1, evaluated_count=1, avg_match=0.5, good_match_share=1.0)
    assert rel[c.id] == service.Relevance(job_count=1)
    assert set(rel) == {a.id, b.id, c.id}


def test_source_relevance_without_profile_counts_jobs_only(db_session):
    a = ensure_source(db_session, "a")
    db_session.add(models.Job(link="https://a.example/1", source=a))
    db_session.commit()

    assert service.source_relevance(db_session) == {a.id: service.Relevance(job_count=1)}
