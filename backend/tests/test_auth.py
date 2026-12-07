"""Sign-in (``app.api.auth``, ``app.services.auth``), as on a self-hosted Pi: the first visit
creates the one account; the API is closed to everyone else."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.api import rate_limit
from app.api.auth import COOKIE, require_user
from app.main import app
from app.models import User, UserSession, utcnow
from app.services import auth
from tests.conftest import sign_up

ADMIN = {"username": "Admin", "password": "correct horse"}


@pytest.fixture
def browser(client):
    """``client`` with real sign-in (the shared fixture skips it)."""
    del app.dependency_overrides[require_user]
    return client


def test_the_api_needs_a_sign_in(browser):
    assert browser.get("/api/work-history").status_code == 401
    assert browser.get("/api/nav/counts").status_code == 401
    assert browser.get("/api/health").status_code == 200
    assert browser.get("/api/auth/state").json() == {
        "username": None,
        "setup": True,
        "signup": False,
        "invite_required": False,
        "managed": False,
    }


def test_the_first_visit_creates_the_only_account(browser, db_session):
    res = browser.post("/api/auth/register", json=ADMIN)
    assert res.status_code == 201, res.text
    cookie = res.headers["set-cookie"]
    assert f"{COOKIE}=" in cookie and "HttpOnly" in cookie and "SameSite=strict" in cookie
    assert "Secure" not in cookie  # the Pi is plain http on the LAN

    assert browser.get("/api/work-history").status_code == 200
    assert browser.get("/api/auth/state").json() == {
        "username": "admin",
        "setup": False,
        "signup": False,
        "invite_required": False,
        "managed": False,
    }
    assert db_session.scalar(select(User.tenant_id)) == "default"  # the existing data

    stranger = TestClient(app)
    assert stranger.post("/api/auth/register", json={**ADMIN, "username": "eve"}).status_code == 403
    assert stranger.get("/api/auth/state").json() == {
        "username": None,
        "setup": False,
        "signup": False,
        "invite_required": False,
        "managed": False,
    }
    assert stranger.get("/api/work-history").status_code == 401


def test_passwords_need_eight_characters(browser):
    assert browser.post("/api/auth/register", json={**ADMIN, "password": "short"}).status_code == 422


def test_sign_out_and_back_in(browser):
    browser.post("/api/auth/register", json=ADMIN)
    assert browser.post("/api/auth/logout").status_code == 204
    assert browser.get("/api/work-history").status_code == 401

    assert browser.post("/api/auth/login", json={**ADMIN, "password": "wrong horse"}).status_code == 401
    assert browser.post("/api/auth/login", json={**ADMIN, "username": "nobody"}).status_code == 401
    assert browser.post("/api/auth/login", json={**ADMIN, "username": " ADMIN "}).status_code == 200
    assert browser.get("/api/work-history").status_code == 200


def test_an_expired_or_forged_session_is_refused(browser, db_session):
    browser.post("/api/auth/register", json=ADMIN)
    db_session.execute(update(UserSession).values(expires_at=utcnow() - timedelta(minutes=1)))
    db_session.commit()
    assert browser.get("/api/work-history").status_code == 401

    browser.cookies.set(COOKIE, "made-up")
    assert browser.get("/api/work-history").status_code == 401


def test_reset_password_signs_every_browser_out(browser, db_session):
    browser.post("/api/auth/register", json=ADMIN)

    password = auth.reset_password(db_session, " Admin ")  # typed as at sign-up

    assert browser.get("/api/work-history").status_code == 401
    assert browser.post("/api/auth/login", json=ADMIN).status_code == 401
    assert browser.post("/api/auth/login", json={**ADMIN, "password": password}).status_code == 200
    with pytest.raises(LookupError):
        auth.reset_password(db_session, "nobody")
    assert auth.main(["reset-password"]) == 2  # usage


def test_password_hashes_are_salted_scrypt():
    first, second = auth.hash_password("pw"), auth.hash_password("pw")
    assert first != second and first.startswith("scrypt$")
    assert auth.verify_password("pw", first) and not auth.verify_password("pW", first)
    assert not auth.verify_password("pw", "garbage")


def test_managed_sign_ups_get_a_tenant_each(managed, db_session):
    alice = sign_up("alice")
    assert alice.get("/api/auth/state").json() == {
        "username": "alice",
        "setup": False,
        "signup": True,
        "invite_required": False,
        "managed": True,
    }
    assert (
        "Secure"
        in alice.post("/api/auth/login", json={"username": "alice", "password": "correct horse"}).headers["set-cookie"]
    )
    sign_up("bob")
    taken = TestClient(app, base_url="https://testserver").post("/api/auth/register", json={**ADMIN, "username": "bob"})
    assert taken.status_code == 409

    tenants = list(db_session.scalars(select(User.tenant_id)))
    assert len(set(tenants)) == 2 and "default" not in tenants


# --- the managed service: invite code, account cap, rate limits ---------------------------


def test_managed_sign_up_needs_the_invite_code(guardrails):
    guardrails(signup_invite_code="open sesame")
    browser = TestClient(app, base_url="https://testserver")
    state = browser.get("/api/auth/state").json()
    assert (state["signup"], state["invite_required"], state["managed"]) == (True, True, True)
    new = {"username": "alice", "password": "correct horse"}
    missing = browser.post("/api/auth/register", json=new)
    assert missing.status_code == 403 and "invite" in missing.json()["detail"]
    assert browser.post("/api/auth/register", json=new | {"invite": "open"}).status_code == 403
    assert browser.post("/api/auth/register", json=new | {"invite": " open sesame "}).status_code == 201


def test_managed_sign_up_closes_at_the_account_cap(guardrails):
    guardrails(max_tenants=1)
    alice = sign_up("alice")
    assert alice.get("/api/auth/state").json()["signup"] is False
    browser = TestClient(app, base_url="https://testserver")
    full = browser.post("/api/auth/register", json={"username": "bob", "password": "correct horse"})
    assert full.status_code == 403 and "full" in full.json()["detail"]
    assert browser.post("/api/auth/login", json={"username": "alice", "password": "correct horse"}).status_code == 200


def test_managed_sign_in_is_rate_limited(managed, monkeypatch):
    monkeypatch.setattr(rate_limit.time, "time", lambda: 1_000_040.0)  # 20 s into a minute
    sign_up("alice")
    browser = TestClient(app, base_url="https://testserver")
    wrong = {"username": "alice", "password": "wrong horse"}
    assert [browser.post("/api/auth/login", json=wrong).status_code for _ in range(10)] == [401] * 10
    limited = browser.post("/api/auth/login", json=wrong)
    assert limited.status_code == 429
    assert limited.headers["Retry-After"] == "40"


def test_managed_rate_limit_counts_the_ip_cloudfront_reports(guardrails, monkeypatch):
    guardrails(client_ip_header="x-viewer-ip")  # the serverless service: every request comes from CloudFront
    monkeypatch.setattr(rate_limit.time, "time", lambda: 1_000_040.0)
    sign_up("alice")
    browser = TestClient(app, base_url="https://testserver")
    wrong = {"username": "alice", "password": "wrong horse"}
    first, second = {"x-viewer-ip": "203.0.113.7"}, {"x-viewer-ip": "198.51.100.9"}
    assert [browser.post("/api/auth/login", json=wrong, headers=first).status_code for _ in range(10)] == [401] * 10
    assert browser.post("/api/auth/login", json=wrong, headers=first).status_code == 429
    assert browser.post("/api/auth/login", json=wrong, headers=second).status_code == 401


def test_self_hosted_sign_in_is_not_rate_limited(browser):
    browser.post("/api/auth/register", json=ADMIN)
    wrong = {"username": "admin", "password": "wrong horse"}
    assert {browser.post("/api/auth/login", json=wrong).status_code for _ in range(12)} == {401}
