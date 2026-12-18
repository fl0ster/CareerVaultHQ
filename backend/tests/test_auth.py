"""Sign-in (``app.api.auth``, ``app.services.auth``), as on a self-hosted Pi: the first visit
creates the one account; the API is closed to everyone else."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.api.auth import COOKIE, require_user
from app.config import get_settings
from app.main import app
from app.models import Tenant, User, UserSession, utcnow
from app.services import auth
from tests.conftest import sign_in_as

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
        "onboarded": False,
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
        "onboarded": False,
    }
    assert db_session.scalar(select(User.tenant_id)) == "default"  # the existing data

    stranger = TestClient(app)
    assert stranger.post("/api/auth/register", json={**ADMIN, "username": "eve"}).status_code == 403
    assert stranger.get("/api/auth/state").json() == {
        "username": None,
        "setup": False,
        "onboarded": False,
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


def test_a_secure_cookie_over_https_or_when_forced(browser, monkeypatch):
    browser.post("/api/auth/register", json=ADMIN)
    https = TestClient(app, base_url="https://testserver")
    assert "Secure" in https.post("/api/auth/login", json=ADMIN).headers["set-cookie"]

    settings = app.dependency_overrides[get_settings]().model_copy(update={"cookie_secure": True})
    app.dependency_overrides[get_settings] = lambda: settings
    assert "Secure" in browser.post("/api/auth/login", json=ADMIN).headers["set-cookie"]


def test_accounts_sharing_the_database_get_a_tenant_each(browser, db_session):
    """``create_account`` (the building block under ``register``) gives each account its own
    tenant; a taken username is refused."""
    sign_in_as("alice")
    sign_in_as("bob")
    with pytest.raises(IntegrityError):
        auth.create_account(db_session, "bob", "correct horse", "other")
    db_session.rollback()
    assert sorted(db_session.scalars(select(User.tenant_id))) == ["alice", "bob"]
    assert db_session.scalar(select(func.count()).select_from(Tenant)) == 2


def test_finishing_the_setup_wizard_is_remembered(browser):
    assert browser.post("/api/auth/onboarded").status_code == 401  # signed out
    assert browser.post("/api/auth/register", json=ADMIN).json()["onboarded"] is False

    res = browser.post("/api/auth/onboarded")
    assert res.status_code == 200, res.text
    assert res.json()["onboarded"] is True
    assert browser.get("/api/auth/state").json()["onboarded"] is True

    browser.post("/api/auth/logout")
    assert browser.get("/api/auth/state").json()["onboarded"] is False  # signed out says nothing
    assert browser.post("/api/auth/login", json=ADMIN).json()["onboarded"] is True


def test_finishing_again_keeps_the_first_time(browser, db_session):
    browser.post("/api/auth/register", json=ADMIN)
    browser.post("/api/auth/onboarded")
    first = db_session.scalar(select(User.onboarded_at))
    browser.post("/api/auth/onboarded")
    db_session.expire_all()
    assert db_session.scalar(select(User.onboarded_at)) == first


def test_each_user_finishes_the_wizard_on_their_own(real_auth):
    alice, bob = sign_in_as("alice"), sign_in_as("bob")
    alice.post("/api/auth/onboarded")
    assert alice.get("/api/auth/state").json()["onboarded"] is True
    assert bob.get("/api/auth/state").json()["onboarded"] is False
