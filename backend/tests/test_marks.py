"""Expiring keys in the database (``app.services.marks``), the serverless stand-in for Redis."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.models import Mark
from app.services import marks

T0 = datetime(2026, 12, 7, 10, 0, tzinfo=UTC)


def at(seconds: float) -> datetime:
    return T0 + timedelta(seconds=seconds)


def test_claim_is_set_if_not_exists_with_expiry(engine):
    assert marks.claim("k", 60, now=at(0)) is True
    assert marks.claim("k", 60, now=at(59)) is False
    assert marks.claim("other", 60, now=at(59)) is True
    assert marks.claim("k", 60, now=at(60)) is True  # expired: claimed again, for a new window
    assert marks.claim("k", 60, now=at(119)) is False


def test_ttl(engine):
    assert marks.ttl("k", now=at(0)) is None
    marks.claim("k", 60, now=at(0))
    assert marks.ttl("k", now=at(15)) == 45
    assert marks.ttl("k", now=at(60)) is None


def test_extend_only_a_live_key(engine):
    marks.claim("k", 60, now=at(0))
    marks.extend("k", 300, now=at(30))
    assert marks.ttl("k", now=at(30)) == 300
    marks.extend("gone", 300, now=at(30))
    assert marks.ttl("gone", now=at(30)) is None


def test_hit_counts_within_a_window_and_starts_over_after_it(engine):
    assert [marks.hit("k", 60, now=at(s)) for s in (0, 10, 59)] == [1, 2, 3]
    assert marks.ttl("k", now=at(30)) == 30  # the window runs from the first hit
    assert marks.hit("k", 60, now=at(60)) == 1
    assert marks.hit("k", 60, now=at(61)) == 2


def test_purge_deletes_long_expired_marks(engine, db_session):
    marks.claim("old", 60, now=at(0))
    marks.claim("recent", 60, now=at(3600))
    marks.claim("live", 7200, now=at(3600))
    assert marks.purge(now=at(3660)) == 0  # "old" expired at 60 s: an hour ago, not more
    assert marks.purge(now=at(3661)) == 1
    assert sorted(db_session.scalars(select(Mark.key))) == ["live", "recent"]
