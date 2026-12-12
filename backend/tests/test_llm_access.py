"""``app.services.llm_access`` and ``/api/openrouter/{status,allowance}``: the per-user monthly
LLM allowance, and the app staying usable (without its LLM features) while the LLM is
unavailable."""

from datetime import UTC, datetime, timedelta
from itertools import count

import httpx
import pytest
from sqlalchemy import select

from app.config import Settings, get_settings
from app.db import session_factory
from app.main import app
from app.models import OpenRouterUsage, User, utcnow
from app.services import auth, llm_access
from app.services.openrouter import AllowanceExhausted, OpenRouterNotConfigured, OpenRouterService
from app.tenancy import tenant_context
from tests.conftest import sign_up, work_history_entry
from tests.test_career_growth import _jobs as career_growth_jobs
from tests.test_career_growth import _offer
from tests.test_openrouter import TEST_CHAT

BASE = "/api/openrouter"
_SOURCES = count()
KEYED = Settings(openrouter_api_key="sk-test", cors_origins=[])


def _spend(session, cost: float, hour: datetime | None = None) -> None:
    session.add(
        OpenRouterUsage(
            hour=hour or utcnow().replace(minute=0, second=0, microsecond=0),
            source=f"tests.{next(_SOURCES)}",  # a row of its own (they are unique per hour and source)
            kind=OpenRouterUsage.KIND_CHAT,
            model="test/model",
            status=OpenRouterUsage.STATUS_OK,
            calls=1,
            cost=cost,
        )
    )
    session.commit()


def _user(session, **allowance) -> User:
    """The self-hosted account (the ``default`` tenant's), with ``allowance`` fields set."""
    user = auth.register(session, "me", "correct horse", multitenant=False)
    for name, value in allowance.items():
        setattr(user, name, value)
    session.commit()
    return user


@pytest.fixture
def keyed(client, monkeypatch):
    """``client`` with an OpenRouter key, for the routes and for code reading the settings."""
    settings = app.dependency_overrides[get_settings]().model_copy(update={"openrouter_api_key": "sk-test"})
    app.dependency_overrides[get_settings] = lambda: settings
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-test")
    get_settings.cache_clear()
    return client


@pytest.fixture
def exhausted(keyed, db_session):
    """``keyed``, with this month's $1 allowance used up."""
    _user(db_session, llm_allowance_enabled=True, llm_allowance_usd=1.0)
    _spend(db_session, 1.25)
    return keyed


# --------------------------------------------------------------------------- service


def test_month_bounds_roll_over_the_year():
    now = datetime(2026, 12, 9, 15, 30, tzinfo=UTC)
    assert llm_access.month_start(now) == datetime(2026, 12, 1, tzinfo=UTC)
    assert llm_access.next_month_start(now) == datetime(2027, 1, 1, tzinfo=UTC)
    assert llm_access.next_month_start(datetime(2026, 3, 31, 23, tzinfo=UTC)) == datetime(2026, 4, 1, tzinfo=UTC)


def test_month_spend_counts_only_this_month(db_session):
    start = llm_access.month_start(utcnow())
    _spend(db_session, 5.0, start - timedelta(hours=1))  # last month
    _spend(db_session, 0.5, start)
    _spend(db_session, 0.25)
    assert llm_access.month_spend(db_session) == pytest.approx(0.75)


def test_the_allowance_is_off_by_default(db_session):
    _user(db_session)
    _spend(db_session, 100.0)
    status = llm_access.llm_status(db_session, KEYED)
    assert status.available and status.reason is None and status.message is None
    assert not status.allowance_enabled and status.limit_usd is None
    assert status.spent_usd == pytest.approx(100.0) and status.editable


def test_spend_at_the_allowance_exhausts_it(db_session):
    _user(db_session, llm_allowance_enabled=True, llm_allowance_usd=2.0)
    _spend(db_session, 1.5)
    assert llm_access.llm_status(db_session, KEYED).available

    _spend(db_session, 0.5)
    status = llm_access.llm_status(db_session, KEYED)
    assert not status.available and status.reason == "allowance_exhausted"
    assert "$2.00" in status.message and "Settings → Cost" in status.message


def test_a_missing_key_wins_over_the_allowance(db_session):
    _user(db_session, llm_allowance_enabled=True, llm_allowance_usd=1.0)
    _spend(db_session, 3.0)
    status = llm_access.llm_status(db_session, Settings(cors_origins=[]))
    assert status.reason == "no_key" and status.message == llm_access.NO_KEY_MESSAGE


def test_no_call_is_made_once_the_allowance_is_used_up(db_session):
    _user(db_session, llm_allowance_enabled=True, llm_allowance_usd=1.0)
    _spend(db_session, 1.0)
    sent = []
    transport = httpx.MockTransport(lambda request: sent.append(request) or httpx.Response(500))
    service = OpenRouterService(db_session, KEYED, transport=transport)
    with pytest.raises(AllowanceExhausted, match="allowance"):
        service.chat("hi", call=TEST_CHAT)
    with pytest.raises(OpenRouterNotConfigured):
        OpenRouterService(db_session, Settings(cors_origins=[]), transport=transport).chat("hi", call=TEST_CHAT)
    assert sent == []


# --------------------------------------------------------------------------- API


def test_status_and_allowance_round_trip(keyed, db_session):
    _user(db_session)
    _spend(db_session, 0.4)
    body = keyed.get(f"{BASE}/status").json()
    assert body["available"] and body["reason"] is None and body["editable"]
    assert body["allowance_enabled"] is False and body["monthly_limit_usd"] is None
    assert body["spent_usd"] == pytest.approx(0.4)
    assert datetime.fromisoformat(body["resets_at"]) == llm_access.next_month_start(utcnow())

    # Turning it on needs an amount, and the amount must be positive.
    assert keyed.put(f"{BASE}/allowance", json={"enabled": True}).status_code == 422
    assert keyed.put(f"{BASE}/allowance", json={"enabled": True, "monthly_limit_usd": 0}).status_code == 422

    body = keyed.put(f"{BASE}/allowance", json={"enabled": True, "monthly_limit_usd": 0.3}).json()
    assert body["allowance_enabled"] and body["monthly_limit_usd"] == 0.3
    assert not body["available"] and body["reason"] == "allowance_exhausted" and body["message"]

    # Off keeps the amount, so turning it back on restores it.
    body = keyed.put(f"{BASE}/allowance", json={"enabled": False}).json()
    assert body["available"] and body["monthly_limit_usd"] == 0.3
    assert keyed.put(f"{BASE}/allowance", json={"enabled": True}).json()["reason"] == "allowance_exhausted"


def test_status_without_a_key(client):
    body = client.get(f"{BASE}/status").json()
    assert not body["available"] and body["reason"] == "no_key" and body["message"] == llm_access.NO_KEY_MESSAGE


def test_managed_users_cannot_change_their_allowance(managed, db_session):
    alice, bob = sign_up("alice"), sign_up("bob")
    _spend(db_session, 3.0)  # the default tenant's, not theirs
    status = alice.get(f"{BASE}/status").json()
    assert status["editable"] is False and status["spent_usd"] == 0
    res = alice.put(f"{BASE}/allowance", json={"enabled": True, "monthly_limit_usd": 5})
    assert res.status_code == 403
    assert db_session.scalar(select(User).where(User.username == "alice")).llm_allowance_enabled is False
    assert bob.get(f"{BASE}/status").json()["mode"] == "tokens"


def _tokens(tenant_id: str, tokens: int, hour: datetime | None = None) -> None:
    """``tokens`` used by ``tenant_id`` (written as that tenant: row-level security on Postgres)."""
    with tenant_context(tenant_id), session_factory()() as session:
        session.add(
            OpenRouterUsage(
                hour=hour or utcnow().replace(minute=0, second=0, microsecond=0),
                source=f"tests.{next(_SOURCES)}",
                kind=OpenRouterUsage.KIND_CHAT,
                model="test/model",
                status=OpenRouterUsage.STATUS_OK,
                calls=1,
                cost=0.01,
                total_tokens=tokens,
            )
        )
        session.commit()


def test_managed_accounts_spend_the_tokens_their_invite_granted(managed, db_session, monkeypatch):
    settings = app.dependency_overrides[get_settings]().model_copy(update={"openrouter_api_key": "sk-test"})
    app.dependency_overrides[get_settings] = lambda: settings
    alice = sign_up("alice", tokens=1000)
    tenant = db_session.scalar(select(User.tenant_id).where(User.username == "alice"))

    status = alice.get(f"{BASE}/status").json()
    assert status["available"] and status["mode"] == "tokens"
    assert status["tokens_granted"] == 1000 and status["tokens_used"] == 0 and status["editable"] is False

    # Last month's tokens count as much as this month's: the allowance never renews.
    _tokens(tenant, 600, llm_access.month_start(utcnow()) - timedelta(days=40))
    _tokens(tenant, 400)
    status = alice.get(f"{BASE}/status").json()
    assert not status["available"] and status["reason"] == "allowance_exhausted"
    assert status["tokens_used"] == 1000 and "administrator" in status["message"]


def test_a_managed_account_without_tokens_has_no_llm(managed, monkeypatch):
    settings = app.dependency_overrides[get_settings]().model_copy(update={"openrouter_api_key": "sk-test"})
    app.dependency_overrides[get_settings] = lambda: settings
    status = sign_up("alice").get(f"{BASE}/status").json()
    assert status["reason"] == "allowance_exhausted" and status["tokens_granted"] == 0


# --------------------------------------------------------------------------- the app without its LLM


def test_journal_notes_still_work_but_nothing_is_regenerated(exhausted, fake_queue):
    role = exhausted.post(
        "/api/work-history",
        json={"kind": "job", "date_start": "2024-01-01", "employer": "Acme", "role": "Engineer", "tech": []},
    ).json()
    url = f"/api/work-history/{role['id']}/journal"
    assert exhausted.post(url, json={"body": "Shipped the API"}).status_code == 201
    assert fake_queue.jobs == []  # no journal refresh queued

    res = exhausted.post(f"{url}/refresh")
    assert res.status_code == 503 and "allowance" in res.json()["detail"]

    # Editing the work history is not an LLM feature.
    res = exhausted.patch(f"/api/work-history/{role['id']}", json={"role": "Staff Engineer"})
    assert res.status_code == 200, res.text
    assert work_history_entry(exhausted, role["id"])["role"] == "Staff Engineer"


def test_status_changes_still_work_but_no_assessment_is_queued(exhausted, db_session, fake_queue):
    app_id = _offer(exhausted, db_session)  # APPLIED, then OFFER: both accepted
    assert exhausted.get(f"/api/applications/{app_id}").json()["events"][-1]["status"]["key"] == "OFFER"
    assert career_growth_jobs(fake_queue) == []

    res = exhausted.post(f"/api/applications/{app_id}/career-growth")
    assert res.status_code == 503 and "allowance" in res.json()["detail"]
