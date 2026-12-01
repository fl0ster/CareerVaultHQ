"""Sources of jobs: the ``scrape_sources`` rows mirroring the job feed's sources (the
scraper service), plus the ``manual`` row of hand-entered jobs.

``sync_sources`` upserts a row per source the feed lists (``GET /v1/sources``) and copies its
health and run bookkeeping; a source that disappeared from the feed is kept (jobs reference
it) with ``module_error = NOT_IN_FEED``. ``enabled`` is the user's subscription and is never
overwritten. ``source_relevance`` aggregates how well each source's jobs match the current
candidate profile.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.integrations.scraper.models import FeedSource
from app.models import CandidateProfile, Job, JobEvaluation, JobParseResult, ScrapeSource

MANUAL_SOURCE_KEY = "manual"
"""Key of the pseudo-source that hand-entered jobs belong to. It has a row (``jobs.source_id``
needs one) but is not a feed source, so it is hidden from the sources API."""

GOOD_MATCH_PROBABILITY = 0.5
"""A ``job_evaluations.match_probability`` at or above this counts as a good match."""

FEED_FIELDS = (
    "name",
    "url",
    "health",
    "module_error",
    "last_run_at",
    "last_success_at",
    "last_error",
    "last_scraped_count",
    "last_new_count",
    "next_scrape_at",
    "interval_seconds",
)
"""``ScrapeSource`` columns copied from the feed on every sync."""


def _ordered(query):
    return query.order_by(ScrapeSource.key)


def is_feed_source(row: ScrapeSource) -> bool:
    """False for the ``manual`` pseudo-source."""
    return row.key != MANUAL_SOURCE_KEY


def list_sources(session: Session) -> list[ScrapeSource]:
    return list(session.scalars(_ordered(select(ScrapeSource))).all())


def subscribed_sources(session: Session) -> list[ScrapeSource]:
    """Sources whose postings the feed sync ingests: enabled and offered by the feed."""
    return [
        row
        for row in session.scalars(
            _ordered(select(ScrapeSource).where(ScrapeSource.enabled.is_(True), ScrapeSource.key != MANUAL_SOURCE_KEY))
        )
        if row.module_error != ScrapeSource.NOT_IN_FEED
    ]


def get_source(session: Session, key: str) -> ScrapeSource | None:
    return session.scalar(select(ScrapeSource).where(ScrapeSource.key == key))


def manual_source(session: Session) -> ScrapeSource:
    """The ``manual`` row, created on first use (flushed, not committed)."""
    row = get_source(session, MANUAL_SOURCE_KEY)
    if row is None:
        row = ScrapeSource(key=MANUAL_SOURCE_KEY, name="Manual", url=None, enabled=False)
        session.add(row)
        session.flush()
    return row


def sync_sources(session: Session, feed: list[FeedSource]) -> list[ScrapeSource]:
    """Mirror ``feed`` (the scraper's source list) into the rows and return every row
    (ordered). Commits. A concurrent sync inserting the same key makes this one roll back
    and re-read what the winner committed."""
    rows = {row.key: row for row in session.scalars(select(ScrapeSource)).all()}
    offered = {source.key for source in feed}
    for source in feed:
        if source.key == MANUAL_SOURCE_KEY:
            continue
        row = rows.get(source.key)
        if row is None:
            row = ScrapeSource(key=source.key, enabled=True)
            session.add(row)
        for field in FEED_FIELDS:
            setattr(row, field, getattr(source, field))
    for key, row in rows.items():
        if key != MANUAL_SOURCE_KEY and key not in offered:
            row.module_error = ScrapeSource.NOT_IN_FEED
            row.health = ScrapeSource.HEALTH_BROKEN
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
    return list_sources(session)


@dataclass(frozen=True)
class Relevance:
    """How a source's jobs score against the latest candidate profile."""

    job_count: int = 0
    """Jobs scraped from the source (evaluated or not)."""
    evaluated_count: int = 0
    """Jobs with a ``job_evaluations`` row for the latest profile."""
    avg_match: float | None = None
    """Mean ``match_probability`` over the evaluated jobs (``None`` when none)."""
    good_match_share: float | None = None
    """Share (0-1) of evaluated jobs at or above ``GOOD_MATCH_PROBABILITY``."""


def source_relevance(session: Session) -> dict[int, Relevance]:
    """``{scrape_sources.id: Relevance}`` for every source that has at least one job."""
    latest = select(func.max(CandidateProfile.id)).scalar_subquery()
    counts = dict(session.execute(select(Job.source_id, func.count()).group_by(Job.source_id)).all())
    evaluated = session.execute(
        select(
            Job.source_id,
            func.count(JobEvaluation.id),
            func.avg(JobEvaluation.match_probability),
            func.sum(case((JobEvaluation.match_probability >= GOOD_MATCH_PROBABILITY, 1), else_=0)),
        )
        .join(JobParseResult, JobParseResult.job_id == Job.id)
        .join(
            JobEvaluation,
            (JobEvaluation.job_parse_result_id == JobParseResult.id) & (JobEvaluation.candidate_profile_id == latest),
        )
        .group_by(Job.source_id)
    ).all()

    result = {source_id: Relevance(job_count=total) for source_id, total in counts.items()}
    for source_id, n, avg, good in evaluated:
        if not n:
            continue
        result[source_id] = Relevance(
            job_count=counts.get(source_id, 0),
            evaluated_count=n,
            avg_match=float(avg),
            good_match_share=(good or 0) / n,
        )
    return result
