"""The managed service's operator tools: the accounts CLI (``app.services.tenants``) and
the launch KPIs (``app.services.kpis``)."""

import json
from datetime import UTC, date, datetime, timedelta

import pytest
from fakeredis import FakeStrictRedis
from rq import Queue
from sqlalchemy import select, update

from app.config import Settings
from app.models import ActivityDay, CandidateDetails, OpenRouterUsage, Tenant, User, WorkHistoryEntry
from app.services import kpis, tenants
from tests.conftest import as_tenant, sign_up

NOW = datetime.now(UTC)
TODAY = NOW.date()


def _tenants(session) -> dict[str, str]:
    return dict(session.execute(select(User.username, User.tenant_id)).all())


def _spend(session, cost, *, status="ok", calls=1, hour=None):
    hour = (hour or NOW).replace(minute=0, second=0, microsecond=0)
    session.add(OpenRouterUsage(hour=hour, source="t", kind="chat", model="m", status=status, calls=calls, cost=cost))
    session.commit()


def _visited(session, tenant_id, *days: date):
    session.add_all(ActivityDay(tenant_id=tenant_id, day=day, sessions=1) for day in days)
    session.commit()


def _signed_up(session, tenant_id, days_ago):
    session.execute(update(Tenant).where(Tenant.id == tenant_id).values(created_at=NOW - timedelta(days=days_ago)))
    session.commit()


def test_the_accounts_list(managed, db_session, capsys):
    sign_up("alice"), sign_up("bob")
    ids = _tenants(db_session)
    with as_tenant(ids["alice"]) as session:
        _spend(session, 0.5)
    _visited(db_session, ids["bob"], date(2026, 5, 1), date(2026, 5, 3))

    rows = {t.username: t for t in tenants.summaries()}

    assert rows["alice"].month_spend == pytest.approx(0.5) and rows["bob"].month_spend == 0
    assert (rows["alice"].last_visit, rows["bob"].last_visit) == (None, date(2026, 5, 3))
    assert rows["alice"].plan == "free"
    assert tenants.main(["list"]) == 0
    assert "alice" in capsys.readouterr().out
    assert tenants.main(["set-plan", "bob", "unlimited"]) == 0
    assert tenants.summaries()[1].plan == "unlimited"
    assert tenants.main(["set-plan", "bob", "gold"]) == 1
    assert tenants.main([]) == 2


def test_the_kpi_snapshot(managed, db_session):
    for name in ("alice", "bob", "carol"):
        sign_up(name)
    ids = _tenants(db_session)
    _signed_up(db_session, ids["alice"], 10)
    _signed_up(db_session, ids["bob"], 8)
    _visited(db_session, ids["alice"], TODAY - timedelta(days=10), TODAY)
    _visited(db_session, ids["bob"], TODAY - timedelta(days=8))
    _visited(db_session, ids["carol"], TODAY)
    with as_tenant(ids["alice"]) as session:
        session.add(WorkHistoryEntry(date_start=date(2020, 1, 1), employer="Acme", role="Dev", tech=[]))
        session.add(CandidateDetails(first_name="Alice", last_name="Smith"))
        session.commit()
        _spend(session, 0.3, calls=3)
        _spend(session, 0.0, status="failed")
        _spend(session, 1.0, hour=NOW - timedelta(days=2))  # this month (or last), not today
    with as_tenant(ids["bob"]) as session:
        session.add(WorkHistoryEntry(date_start=date(2020, 1, 1), employer="Acme", role="Dev", tech=[]))
        session.commit()  # no name yet: not set up
    queue = Queue("jobs", connection=FakeStrictRedis())
    queue.enqueue(print, "waiting")
    settings = Settings(cors_origins=[], multitenant=True, max_tenants=25, llm_monthly_limit_usd=0.2)

    snapshot = kpis.snapshot(queue, settings, NOW)

    assert snapshot["Accounts"] == 3 and snapshot["SignupSlotsLeft"] == 22
    assert (snapshot["Signups24h"], snapshot["Signups7d"]) == (1, 1)
    assert snapshot["ActivatedPercent"] == 33.3
    assert (snapshot["DailyActiveUsers"], snapshot["WeeklyActiveUsers"], snapshot["MonthlyActiveUsers"]) == (2, 2, 3)
    assert snapshot["StickinessPercent"] == 66.7
    assert snapshot["Week1RetentionPercent"] == 50.0  # alice came back, bob did not
    assert snapshot["LlmCost24hUsd"] == pytest.approx(0.3)
    assert snapshot["OpenRouterFailurePercent"] == 25.0
    assert snapshot["TenantsOutOfAllowance"] == 1
    assert snapshot["QueueDepth"] == 1 and snapshot["FailedJobs"] == 0

    metrics = kpis.as_metric_data(snapshot)
    assert {"MetricName": "Accounts", "Value": 3.0, "Unit": "Count"} in metrics
    assert json.dumps(metrics)
    assert "Week-1 retention (sign-ups 7-13 days ago)" in kpis.report(snapshot, NOW)
    assert "SignupSlotsLeft" not in kpis.snapshot(None, Settings(cors_origins=[], multitenant=True), NOW)
