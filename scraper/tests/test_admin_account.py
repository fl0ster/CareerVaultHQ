"""The config page's own admin accounts (``careervault_scraper.admin_auth``): created from
outside the web, cookie sessions, lockout, the Origin check and the ``require_admin`` order."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from careervault_scraper import admin_auth, db
from careervault_scraper.__main__ import main
from careervault_scraper.api import create_app
from careervault_scraper.store import Admin, AdminSession
from tests.conftest import write_source

ORIGIN = {"Origin": "http://testserver"}


def reset(username: str = "ops") -> str:
    with db.session_factory()() as session:
        return admin_auth.reset_password(session, username)


def sign_in(client: TestClient, password: str, username: str = "ops"):
    return client.post("/admin/login", json={"username": username, "password": password}, headers=ORIGIN)


def test_reset_password_creates_the_account_with_a_new_password_each_time(client, session):
    first, second = reset(), reset()
    assert first != second and len(first) >= 20
    stored = session.scalar(select(Admin).where(Admin.username == "ops")).password_hash
    assert stored.startswith("scrypt$") and second not in stored
    assert sign_in(client, first).status_code == 401
    assert sign_in(client, second).status_code == 204


def test_a_reset_ends_the_accounts_sessions(client):
    sign_in(client, reset())
    assert client.get("/v1/admin/config").status_code == 200
    reset()
    assert client.get("/v1/admin/config").status_code == 401


def test_the_cli_prints_a_new_password(client, capsys):
    assert main(["admin", "reset-password", "ops"]) == 0
    password = capsys.readouterr().out.strip().rsplit(" ", 1)[-1]
    assert sign_in(client, password).status_code == 204
    assert main(["admin", "reset-password", "not a name!"]) == 1
    assert main(["admin", "set-password", "ops"]) == 2


def test_sign_in_sets_a_strict_http_only_secure_cookie(settings, session):
    password = reset()
    with TestClient(create_app(settings), base_url="https://scraper.example") as browser:
        res = browser.post(
            "/admin/login", json={"username": "ops", "password": password}, headers={"Origin": "https://scraper.example"}
        )
        assert res.status_code == 204
        cookie = res.headers["set-cookie"].lower()
        assert all(part in cookie for part in ("httponly", "samesite=strict", "secure", "max-age=43200"))
        token = res.cookies[admin_auth.COOKIE]
        assert browser.get("/v1/admin/config").status_code == 200
    assert session.get(AdminSession, token) is None  # only its hash is stored


def test_a_session_opens_the_admin_routes_and_the_feed_token_no_longer_does(client, settings, monkeypatch):
    monkeypatch.setattr(settings, "token", "feed")
    feed = {"Authorization": "Bearer feed"}
    assert client.get("/v1/admin/config", headers=feed).status_code == 200  # no account yet: the older rule
    password = reset()
    assert client.get("/v1/admin/config", headers=feed).status_code == 401
    assert sign_in(client, password).status_code == 204
    assert client.get("/v1/admin/config").status_code == 200
    assert client.get("/v1/postings").status_code == 401  # the feed still wants its token
    assert client.get("/admin/me").json() == {"signed_in": True, "username": "ops", "mode": "account"}


def test_the_admin_token_still_opens_it_for_scripts(client, settings, monkeypatch):
    monkeypatch.setattr(settings, "admin_token", "admin-secret")
    reset()
    assert client.get("/v1/admin/config", headers={"Authorization": "Bearer admin-secret"}).status_code == 200
    assert client.get("/v1/admin/config", headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_changes_need_the_pages_own_origin(client, sources_dir):
    write_source(sources_dir, "fake")
    sign_in(client, reset())
    assert client.get("/v1/admin/sources").status_code == 200  # reading needs none
    assert client.patch("/v1/admin/sources/fake", json={"enabled": False}).status_code == 403
    evil = {"Origin": "https://evil.example"}
    assert client.patch("/v1/admin/sources/fake", json={"enabled": False}, headers=evil).status_code == 403
    assert client.patch("/v1/admin/sources/fake", json={"enabled": False}, headers=ORIGIN).status_code == 200
    login = client.post("/admin/login", json={"username": "ops", "password": "x"}, headers=evil)
    assert login.status_code == 403


def test_ten_failures_lock_the_username(client):
    password = reset()
    assert [sign_in(client, "wrong").status_code for _ in range(10)] == [401] * 10
    locked = sign_in(client, password)
    assert locked.status_code == 429 and 500 < int(locked.headers["Retry-After"]) <= 601
    assert sign_in(client, "x", username="someone").status_code == 401  # other names are not locked


def test_the_lock_and_old_failures_expire(client, monkeypatch):
    password = reset()
    for _ in range(10):
        sign_in(client, "wrong")
    later = admin_auth.utcnow() + timedelta(minutes=11)
    monkeypatch.setattr(admin_auth, "utcnow", lambda: later)
    assert sign_in(client, password).status_code == 204


def test_unknown_usernames_count_too(client):
    assert {sign_in(client, "x", username="nobody").status_code for _ in range(10)} == {401}
    assert sign_in(client, "x", username="nobody").status_code == 429


def test_sign_out(client):
    sign_in(client, reset())
    assert client.post("/admin/logout").status_code == 403  # no Origin
    assert client.post("/admin/logout", headers=ORIGIN).status_code == 204
    assert client.get("/v1/admin/config").status_code == 401


def test_open_without_accounts_or_tokens(client):
    assert client.get("/v1/admin/config").status_code == 200
    assert client.get("/admin/me").json() == {"signed_in": False, "username": None, "mode": "token"}


def test_on_lambda_only_an_account_opens_the_page(settings, monkeypatch):
    monkeypatch.setattr(settings, "lambda_role", "api")
    with TestClient(create_app(settings)) as browser:
        assert browser.get("/v1/admin/config").status_code == 401
        assert browser.get("/admin/me").json()["mode"] == "account"


@pytest.mark.parametrize("username", ["", "a b", "x" * 65, "ops/1"])
def test_usernames_are_plain(username):
    with pytest.raises(ValueError):
        reset(username)
