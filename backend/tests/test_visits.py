"""The managed service runs no scheduler: the user's visits queue the periodic work
(``POST /api/activity``, ``app.scheduler.visit``, ``app.services.activity``)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app import models
from app.models import ActivityDay, User
from app.scheduler import scheduler, visit
from app.services import activity, marks
from app.tenancy import tenant_context
from tests.conftest import as_tenant, ensure_source, sign_up

BASE = "/api/activity"


@pytest.fixture
def alice(managed):
    return sign_up("alice")


@pytest.fixture
def tenant(alice, db_session):
    return db_session.scalar(select(User.tenant_id).where(User.username == "alice"))


def _not_due(fake_queue, tenant, task, seconds=600):
    with tenant_context(tenant):
        assert marks.claim(visit.visit_key(task), seconds)


def _score(session, *, probability, created_at=None, **fields):
    """A job parsed now and scored ``probability`` against a profile."""
    profile = session.scalar(select(models.CandidateProfile)) or models.CandidateProfile(content="Dev")
    job = models.Job(link=f"https://x.io/{uuid.uuid4().hex}", source=ensure_source(session))
    parsed = models.JobParseResult(job=job, title="Dev")
    evaluation = models.JobEvaluation(
        job_parse_result=parsed, candidate_profile=profile, match_probability=probability, **fields
    )
    if created_at:
        evaluation.created_at = created_at
    session.add_all([profile, job, parsed, evaluation])
    session.commit()


def test_self_hosted_has_no_visits(client):
    assert client.post(BASE).status_code == 404
    assert client.get(BASE).status_code == 404


def test_a_visit_queues_what_is_due_once(alice, fake_queue):
    first = alice.post(BASE)
    assert first.status_code == 200, first.text
    assert first.json()["started"] == ["feed", "cleanup"]  # the sync queues the scoring itself
    queued = len(fake_queue.jobs)
    assert queued == 2

    again = alice.post(BASE).json()
    assert again["started"] == []
    assert len(fake_queue.jobs) == queued
    assert alice.get(BASE).json()["started"] == []


def test_scoring_is_queued_between_feed_syncs(alice, tenant, fake_queue):
    _not_due(fake_queue, tenant, visit.FEED)
    assert alice.post(BASE).json()["started"] == ["evaluate", "cleanup"]
    assert alice.post(BASE).json()["started"] == []


def test_no_scoring_once_todays_cap_is_reached(guardrails, alice, tenant, fake_queue, db_session):
    guardrails(evaluation_daily_cap=1)
    _not_due(fake_queue, tenant, visit.FEED)
    with as_tenant(tenant) as session:
        _score(session, probability=0.9)
    body = alice.post(BASE).json()
    assert body["started"] == ["cleanup"]
    assert (body["scored_today"], body["daily_cap"]) == (1, 1)
    assert body["resting"] == "Today's 1 jobs are scored. More tomorrow."


def test_no_scoring_without_allowance(guardrails, alice, tenant, fake_queue, db_session):
    guardrails(llm_monthly_limit_usd=0.01)
    _not_due(fake_queue, tenant, visit.FEED)
    with as_tenant(tenant) as session:
        session.add(
            models.OpenRouterUsage(
                hour=datetime.now(UTC), source="t", kind="chat", model="m", status="ok", calls=1, cost=0.02
            )
        )
        session.commit()
    body = alice.post(BASE).json()
    assert "evaluate" not in body["started"]
    assert body["resting"].startswith("This account's AI allowance")
    assert body["allowance"]["blocked"] == body["resting"]


def test_gmail_is_checked_at_most_once_a_minute(alice, monkeypatch):
    ticks = []

    class Gmail:
        def __init__(self, queue, settings):
            pass

        def tick(self):
            ticks.append(1)
            return "enqueued"

    monkeypatch.setattr(visit, "GmailMonitorScheduler", Gmail)
    assert "gmail" in alice.post(BASE).json()["started"]
    alice.post(BASE)
    assert len(ticks) == 1


def test_todays_summary(guardrails, alice, tenant, db_session):
    guardrails(evaluation_daily_cap=150)
    now = datetime.now(UTC)
    with as_tenant(tenant) as session:
        _score(session, probability=0.9)
        _score(session, probability=0.95, work_mode_excluded=True)
        _score(session, probability=0.8, location_probability=0.1)
        _score(session, probability=0.3)
        _score(session, probability=0.9, created_at=now - timedelta(days=2))  # parsed today, scored before

    body = alice.post(BASE).json()
    assert (body["found_today"], body["scored_today"], body["strong_today"]) == (5, 4, 1)
    assert body["daily_cap"] == 150 and body["resting"] is None
    next_check = datetime.fromisoformat(body["next_check_at"])
    assert timedelta(minutes=14) < next_check - now <= timedelta(minutes=15, seconds=5)
    assert body["allowance"]["plan"] == "free"


def test_visits_are_counted_in_sessions(engine, db_session):
    day = datetime(2026, 5, 4, 10, tzinfo=UTC)
    db_session.add(models.Tenant(id="t1"))
    db_session.commit()
    with tenant_context("t1"):
        assert activity.record_visit(db_session, day)
        assert not activity.record_visit(db_session, day + timedelta(minutes=5))
        assert not activity.record_visit(db_session, day + timedelta(minutes=30))  # 25 minutes after the last
        assert activity.record_visit(db_session, day + timedelta(hours=2))  # over 30 minutes without a visit
        assert activity.record_visit(db_session, day.replace(hour=23, minute=50))
        assert not activity.record_visit(db_session, day.replace(hour=23, minute=50) + timedelta(minutes=20))
    db_session.expire_all()
    rows = db_session.execute(select(ActivityDay.day, ActivityDay.sessions).order_by(ActivityDay.day)).all()
    assert rows == [(day.date(), 3), (day.date() + timedelta(days=1), 0)]  # past midnight, same session


def test_the_scheduler_does_not_run_in_the_managed_service(monkeypatch):
    monkeypatch.setenv("MULTITENANT", "true")
    scheduler.get_settings.cache_clear()
    monkeypatch.setattr(scheduler, "init_db", lambda: pytest.fail("the scheduler started"))
    scheduler.run_scheduler()
