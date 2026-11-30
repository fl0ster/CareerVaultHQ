from datetime import UTC, datetime

from app import models
from app.integrations.scraper.models import FeedSource
from app.services import sources as service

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
