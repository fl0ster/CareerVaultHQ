"""The managed service's monthly AI allowance (``app.services.llm_budget``) and how the
OpenRouter client treats a refused key (``app.services.openrouter``)."""

from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select

from app.config import Settings
from app.llm_calls import ChatCall
from app.models import OpenRouterUsage, User
from app.services import llm_budget
from app.services.openrouter import (
    LlmAllowanceExceeded,
    OpenRouterError,
    OpenRouterKeyRefused,
    OpenRouterService,
    OpenRouterUnavailable,
)
from app.services.tenants import set_plan
from tests.conftest import as_tenant, sign_up

CALL = ChatCall(key="test_chat", source="tests.chat", model="test/chat", purpose="tests", used_in="tests")
NOW = datetime(2026, 3, 14, 12, tzinfo=UTC)
MANAGED = Settings(openrouter_api_key="sk-test", cors_origins=[], multitenant=True, llm_monthly_limit_usd=1.0)


def _spend(session, cost: float, hour: datetime) -> None:
    session.add(OpenRouterUsage(hour=hour, source="tests", kind="chat", model="m", status="ok", calls=1, cost=cost))
    session.commit()


def _ok(_request):
    body = {"id": "g", "model": "m", "choices": [{"message": {"content": "hi"}}], "usage": {"cost": 0.001}}
    return httpx.Response(200, json=body)


def test_the_period_is_the_utc_month():
    assert llm_budget.period(NOW) == (datetime(2026, 3, 1, tzinfo=UTC), datetime(2026, 4, 1, tzinfo=UTC))
    assert llm_budget.period(datetime(2026, 12, 31, 23, tzinfo=UTC))[1] == datetime(2027, 1, 1, tzinfo=UTC)


def test_no_limit_without_the_managed_service_or_a_set_limit(db_session):
    _spend(db_session, 50.0, NOW)
    self_hosted = Settings(cors_origins=[], llm_monthly_limit_usd=1.0)
    no_limit = Settings(cors_origins=[], multitenant=True)
    assert llm_budget.blocked(db_session, self_hosted, NOW) is None
    assert llm_budget.blocked(db_session, no_limit, NOW) is None
    assert llm_budget.allowance(db_session, self_hosted, NOW).limit is None


def test_only_this_months_spend_counts(db_session):
    _spend(db_session, 5.0, datetime(2026, 2, 28, 23, tzinfo=UTC))
    _spend(db_session, 0.4, datetime(2026, 3, 1, tzinfo=UTC))
    allowance = llm_budget.allowance(db_session, MANAGED, NOW)
    assert allowance.used == pytest.approx(0.4)
    assert allowance.blocked is None

    _spend(db_session, 0.6, NOW - timedelta(hours=1))
    reason = llm_budget.blocked(db_session, MANAGED, NOW)
    assert reason == "This account's AI allowance for the month ($1.00) is used up. It renews on 1 April (UTC)."


def test_a_call_over_the_allowance_is_refused_before_any_request(db_session):
    _spend(db_session, 1.0, datetime.now(UTC))
    seen = []
    service = OpenRouterService(db_session, MANAGED, transport=httpx.MockTransport(lambda r: seen.append(r) or _ok(r)))
    with pytest.raises(LlmAllowanceExceeded, match="used up") as exc_info:
        service.chat("hi", call=CALL)
    assert isinstance(exc_info.value, OpenRouterUnavailable) and exc_info.value.http_status == 429
    assert seen == []
    assert db_session.scalar(select(OpenRouterUsage.calls)) == 1  # nothing recorded


def test_allowances_are_kept_per_tenant(managed, db_session):
    sign_up("alice"), sign_up("bob")
    tenants = dict(db_session.execute(select(User.username, User.tenant_id)).all())
    with as_tenant(tenants["alice"]) as session:
        _spend(session, 2.0, NOW)
        assert llm_budget.blocked(session, MANAGED, NOW)
    with as_tenant(tenants["bob"]) as session:
        assert llm_budget.blocked(session, MANAGED, NOW) is None


def test_the_unlimited_plan_has_no_limit(managed, db_session):
    sign_up("alice")
    [tenant] = db_session.scalars(select(User.tenant_id))
    set_plan(db_session, "Alice", llm_budget.PLAN_UNLIMITED)
    with as_tenant(tenant) as session:
        _spend(session, 20.0, NOW)
        allowance = llm_budget.allowance(session, MANAGED, NOW)
    assert (allowance.plan, allowance.limit, allowance.blocked) == ("unlimited", None, None)
    with pytest.raises(ValueError, match="unknown plan"):
        set_plan(db_session, "alice", "gold")
    with pytest.raises(LookupError):
        set_plan(db_session, "nobody", "free")


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (401, {"error": {"message": "No auth credentials found"}}),
        (402, {"error": {"message": "Insufficient credits"}}),
        (403, {"error": {"message": "Forbidden", "metadata": {"limit_source": "openrouter_key_limit"}}}),
        (403, {"error": {"message": "Key limit exceeded (monthly limit)"}}),
    ],
)
def test_a_refused_key_aborts_the_run(db_session, status, body):
    service = OpenRouterService(
        db_session,
        Settings(openrouter_api_key="sk-test", cors_origins=[]),
        transport=httpx.MockTransport(lambda r: httpx.Response(status, json=body)),
    )
    with pytest.raises(OpenRouterKeyRefused) as exc_info:
        service.chat("hi", call=CALL)
    assert exc_info.value.http_status == 503


def test_a_moderation_refusal_fails_only_the_request(db_session):
    body = {"error": {"message": "Input flagged", "metadata": {"reasons": ["violence"]}}}
    service = OpenRouterService(
        db_session,
        Settings(openrouter_api_key="sk-test", cors_origins=[]),
        transport=httpx.MockTransport(lambda r: httpx.Response(403, json=body)),
    )
    with pytest.raises(OpenRouterError) as exc_info:
        service.chat("hi", call=CALL)
    assert not isinstance(exc_info.value, OpenRouterUnavailable)


# --- API -------------------------------------------------------------------------------


def test_the_allowance_endpoint_self_hosted(client):
    body = client.get("/api/openrouter/allowance").json()
    assert (body["plan"], body["limit"], body["used"], body["blocked"]) == ("free", None, 0.0, None)


def test_the_allowance_endpoint_and_the_429(guardrails, db_session):
    guardrails(llm_monthly_limit_usd=0.5, openrouter_api_key="sk-test")
    alice = sign_up("alice")
    [tenant] = db_session.scalars(select(User.tenant_id))
    with as_tenant(tenant) as session:
        _spend(session, 0.2, datetime.now(UTC))
    body = alice.get("/api/openrouter/allowance").json()
    assert (body["limit"], body["used"], body["blocked"]) == (0.5, pytest.approx(0.2), None)

    role = alice.post(
        "/api/work-history", json={"kind": "job", "date_start": "2024-01-01", "employer": "A", "role": "R", "tech": []}
    ).json()
    alice.post(f"/api/work-history/{role['id']}/journal", json={"body": "Note"})  # now stale
    with as_tenant(tenant) as session:
        _spend(session, 0.3, datetime.now(UTC))
    assert alice.get("/api/openrouter/allowance").json()["blocked"].startswith("This account's AI allowance")
    refused = alice.post(f"/api/work-history/{role['id']}/journal/refresh")
    assert refused.status_code == 429
    assert "used up" in refused.json()["detail"]
