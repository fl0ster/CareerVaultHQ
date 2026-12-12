"""The managed service while invite only: sign-up with an invite code, early-access requests, and
the admin console (``app.services.admin``, ``/api/admin``)."""

from itertools import count

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select

from app.config import get_settings
from app.db import session_factory
from app.main import app
from app.models import (
    EarlyAccessRequest,
    GeneratedCV,
    InviteCode,
    Job,
    OpenRouterUsage,
    Tenant,
    User,
    WorkHistoryEntry,
    utcnow,
)
from app.services import auth
from app.tenancy import tenant_context
from tests.conftest import make_invite, sign_up
from tests.test_cv_task import _seed as seed_cv

ADMIN = "/api/admin"
PASSWORD = "correct horse"


def _browser() -> TestClient:
    return TestClient(app, base_url="https://testserver")


def _register(username: str, invite_code: str | None) -> "tuple[int, TestClient]":
    browser = _browser()
    body = {"username": username, "password": PASSWORD}
    if invite_code is not None:
        body["invite_code"] = invite_code
    return browser.post("/api/auth/register", json=body).status_code, browser


def _admin(db_session) -> TestClient:
    """A browser signed in as a new administrator, ``root``."""
    password = auth.create_admin(db_session, "Root")
    browser = _browser()
    res = browser.post("/api/auth/login", json={"username": "root", "password": password})
    assert res.status_code == 200 and res.json()["admin"] is True, res.text
    return browser


def _user(db_session, username: str) -> User:
    db_session.expire_all()
    return db_session.scalar(select(User).where(User.username == username))


_SOURCES = count()


def _use_tokens(tenant_id: str, tokens: int, cost: float = 0.5) -> None:
    with tenant_context(tenant_id), session_factory()() as session:
        session.add(
            OpenRouterUsage(
                hour=utcnow().replace(minute=0, second=0, microsecond=0),
                source=f"tests.{next(_SOURCES)}",  # a row of its own
                kind=OpenRouterUsage.KIND_CHAT,
                model="test/model",
                status=OpenRouterUsage.STATUS_OK,
                calls=1,
                cost=cost,
                total_tokens=tokens,
            )
        )
        session.commit()


# --------------------------------------------------------------------------- sign-up


def test_signing_up_needs_an_unused_invite_code(managed, db_session):
    assert managed.get("/api/auth/state").json()["invite_only"] is True
    assert _register("alice", None)[0] == 403
    assert _register("alice", "NOPE-NOPE-NOPE")[0] == 403

    code = make_invite(tokens=5000)
    # Typed in lower case with spaces around it: still the code.
    status, alice = _register("alice", f"  {code.lower()} ")
    assert status == 201
    assert alice.get("/api/auth/state").json()["username"] == "alice"
    user = _user(db_session, "alice")
    assert user.llm_tokens_granted == 5000 and not user.is_admin

    invite = db_session.scalar(select(InviteCode).where(InviteCode.code == code))
    assert invite.used_at is not None and invite.used_by_username == "alice" and invite.used_by_user_id == user.id

    # Single use.
    assert _register("bob", code)[0] == 403
    assert _user(db_session, "bob") is None


def test_a_taken_username_does_not_use_up_the_code(managed, db_session):
    sign_up("alice")
    code = make_invite()
    assert _register("alice", code)[0] == 409
    assert db_session.scalar(select(InviteCode.used_at).where(InviteCode.code == code)) is None
    assert _register("bob", code)[0] == 201


def test_without_invite_only_anyone_signs_up(managed):
    settings = app.dependency_overrides[get_settings]().model_copy(update={"invite_only": False})
    app.dependency_overrides[get_settings] = lambda: settings
    assert managed.get("/api/auth/state").json()["invite_only"] is False
    assert _register("alice", None)[0] == 201


# --------------------------------------------------------------------------- early access


def test_early_access_requests_are_kept_once(managed, db_session):
    url = "/api/auth/early-access"
    assert managed.post(url, json={"email": " Alice@Example.com "}).status_code == 202
    assert managed.post(url, json={"email": "alice@example.com"}).status_code == 202  # same answer
    assert managed.post(url, json={"email": "not an address"}).status_code == 422
    assert list(db_session.scalars(select(EarlyAccessRequest.email))) == ["alice@example.com"]


def test_early_access_is_managed_only(client):
    assert client.post("/api/auth/early-access", json={"email": "a@example.com"}).status_code == 404


# --------------------------------------------------------------------------- who may use the console


def test_the_console_is_for_administrators_only(managed):
    alice = sign_up("alice")
    assert alice.get("/api/auth/state").json()["admin"] is False
    for path in ("/users", "/invites", "/early-access"):
        assert alice.get(f"{ADMIN}{path}").status_code == 403
        assert _browser().get(f"{ADMIN}{path}").status_code == 401


def test_self_hosted_has_no_console(client):
    from app.api.auth import require_user

    app.dependency_overrides[require_user] = lambda: User(username="me", is_admin=True)
    assert client.get(f"{ADMIN}/users").status_code == 404


def test_create_admin_promotes_or_creates(db_session):
    db_session.add(Tenant(id="t1"))
    db_session.add(User(username="alice", password_hash=auth.hash_password("pw"), tenant_id="t1"))
    db_session.commit()
    assert auth.create_admin(db_session, " ALICE ") is None
    assert _user(db_session, "alice").is_admin

    password = auth.create_admin(db_session, "root")
    root = _user(db_session, "root")
    assert root.is_admin and auth.verify_password(password, root.password_hash)
    assert root.tenant_id not in ("t1", "default")


# --------------------------------------------------------------------------- invite codes


def test_generating_and_revoking_invite_codes(managed, db_session):
    root = _admin(db_session)
    res = root.post(f"{ADMIN}/invites", json={"token_allowance": 20000, "count": 3, "note": "meetup"})
    assert res.status_code == 201, res.text
    codes = res.json()
    assert len(codes) == 3 and len({c["code"] for c in codes}) == 3
    assert all(c["token_allowance"] == 20000 and c["note"] == "meetup" and c["created_by"] == "root" for c in codes)

    assert root.post(f"{ADMIN}/invites", json={"token_allowance": -1}).status_code == 422
    assert root.post(f"{ADMIN}/invites", json={"token_allowance": 1, "count": 51}).status_code == 422

    # Sign up with one: its account starts with that allowance, and the code shows who used it.
    assert _register("alice", codes[0]["code"])[0] == 201
    assert _user(db_session, "alice").llm_tokens_granted == 20000
    listed = root.get(f"{ADMIN}/invites").json()["items"]
    assert [c["used_by_username"] for c in listed] == [None, None, "alice"]  # unused first

    # Unused codes can be revoked; used ones stay on record.
    assert root.delete(f"{ADMIN}/invites/{codes[1]['id']}").status_code == 204
    assert _register("bob", codes[1]["code"])[0] == 403
    assert root.delete(f"{ADMIN}/invites/{codes[0]['id']}").status_code == 409
    assert root.delete(f"{ADMIN}/invites/9999").status_code == 404


def test_inviting_an_early_access_request(managed, db_session):
    root = _admin(db_session)
    managed.post("/api/auth/early-access", json={"email": "alice@example.com"})
    managed.post("/api/auth/early-access", json={"email": "bob@example.com"})
    requests = root.get(f"{ADMIN}/early-access").json()["items"]
    assert [r["email"] for r in requests] == ["bob@example.com", "alice@example.com"]
    assert all(r["invite"] is None for r in requests)

    alice_id = next(r["id"] for r in requests if r["email"] == "alice@example.com")
    res = root.post(f"{ADMIN}/invites", json={"token_allowance": 100, "early_access_id": alice_id})
    assert res.status_code == 201 and res.json()[0]["note"] == "alice@example.com"
    invited = next(r for r in root.get(f"{ADMIN}/early-access").json()["items"] if r["id"] == alice_id)
    assert invited["invite"]["code"] == res.json()[0]["code"]

    assert root.post(f"{ADMIN}/invites", json={"token_allowance": 1, "early_access_id": 999}).status_code == 404
    assert root.delete(f"{ADMIN}/early-access/{alice_id}").status_code == 204
    assert [r["email"] for r in root.get(f"{ADMIN}/early-access").json()["items"]] == ["bob@example.com"]


# --------------------------------------------------------------------------- accounts


def test_accounts_show_their_usage_and_get_more_tokens_only_from_a_grant(managed, db_session):
    root = _admin(db_session)
    sign_up("alice", tokens=1000)
    sign_up("bob", tokens=50)
    _use_tokens(_user(db_session, "alice").tenant_id, 700, cost=0.25)
    _use_tokens(_user(db_session, "alice").tenant_id, 100, cost=0.05)

    users = {u["username"]: u for u in root.get(f"{ADMIN}/users").json()["items"]}
    assert set(users) == {"root", "alice", "bob"}
    alice = users["alice"]
    assert alice["tokens_granted"] == 1000 and alice["tokens_used"] == 800
    assert alice["cost_usd"] == pytest.approx(0.30) and alice["last_seen_at"] is not None
    assert users["bob"]["tokens_used"] == 0 and users["root"]["is_admin"] is True

    res = root.post(f"{ADMIN}/users/{alice['id']}/grant", json={"tokens": 5000})
    assert res.status_code == 200, res.text
    assert res.json()["tokens_granted"] == 6000 and res.json()["tokens_used"] == 800
    assert root.post(f"{ADMIN}/users/{alice['id']}/grant", json={"tokens": 0}).status_code == 422
    assert root.post(f"{ADMIN}/users/9999/grant", json={"tokens": 1}).status_code == 404


def test_deleting_an_account_removes_its_data(managed, db_session, engine, cv_root):
    root = _admin(db_session)
    alice, bob = sign_up("alice"), sign_up("bob")
    entry = {"kind": "job", "date_start": "2024-01-01", "employer": "Globex", "role": "Engineer", "tech": []}
    assert alice.post("/api/work-history", json=entry).status_code == 201
    assert bob.post("/api/work-history", json=entry).status_code == 201
    alice_user = _user(db_session, "alice")
    tenant = alice_user.tenant_id
    _use_tokens(tenant, 10)
    with tenant_context(tenant):  # a job, its company, parse result, details and a CV with its files
        cv_id = seed_cv(engine)
    folder = cv_root.resolve() / str(cv_id)
    folder.mkdir(parents=True)
    (folder / "cv.pdf").write_bytes(b"%PDF")

    users = {u["username"]: u["id"] for u in root.get(f"{ADMIN}/users").json()["items"]}
    assert root.delete(f"{ADMIN}/users/{users['root']}").status_code == 409  # not yourself
    assert root.delete(f"{ADMIN}/users/{users['alice']}").status_code == 204
    assert root.delete(f"{ADMIN}/users/{users['alice']}").status_code == 404

    assert _user(db_session, "alice") is None
    assert db_session.get(Tenant, tenant) is None
    assert alice.get("/api/work-history").status_code == 401  # signed out with it
    with tenant_context(tenant), session_factory()() as session:
        assert session.scalars(select(WorkHistoryEntry)).all() == []
        assert session.scalars(select(OpenRouterUsage)).all() == []
    assert len(bob.get("/api/work-history").json()) == 1  # nobody else's
    # The code alice signed up with still says who used it.
    assert "alice" in [c["used_by_username"] for c in root.get(f"{ADMIN}/invites").json()["items"]]
    assert not folder.exists()
    with tenant_context(tenant), session_factory()() as session:
        assert session.scalars(select(GeneratedCV)).all() == []
        assert session.scalars(select(Job)).all() == []


# --------------------------------------------------------------------------- paging


def test_the_lists_are_paged(managed, db_session):
    root = _admin(db_session)
    for i in range(5):
        managed.post("/api/auth/early-access", json={"email": f"person{i}@example.com"})
    first = root.get(f"{ADMIN}/early-access", params={"limit": 2}).json()
    assert [r["email"] for r in first["items"]] == ["person4@example.com", "person3@example.com"]
    assert first["total"] == 5 and first["has_more"] is True and first["waiting"] == 5
    last = root.get(f"{ADMIN}/early-access", params={"offset": 4, "limit": 2}).json()
    assert [r["email"] for r in last["items"]] == ["person0@example.com"] and last["has_more"] is False
    assert root.get(f"{ADMIN}/early-access", params={"limit": 201}).status_code == 422

    root.post(f"{ADMIN}/invites", json={"token_allowance": 1, "count": 3})
    sign_up("alice")  # uses a code of its own: 4 codes, 3 unused
    invites = root.get(f"{ADMIN}/invites", params={"limit": 3}).json()
    assert invites["total"] == 4 and invites["unused"] == 3 and invites["has_more"] is True
    assert all(c["used_at"] is None for c in invites["items"])  # unused first

    accounts = root.get(f"{ADMIN}/users", params={"limit": 1}).json()
    assert accounts["total"] == 2 and [u["username"] for u in accounts["items"]] == ["alice"]
    assert root.get(f"{ADMIN}/users", params={"limit": 101}).status_code == 422


def test_listing_accounts_reads_usage_in_one_query(managed, db_session, engine):
    """No query per account (SQLite; on Postgres row-level security needs one per account)."""
    root = _admin(db_session)
    for name in ("alice", "bob", "carol"):
        sign_up(name)
        _use_tokens(_user(db_session, name).tenant_id, 10)
    statements = []

    def record(conn, cursor, statement, *args):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        users = root.get(f"{ADMIN}/users").json()["items"]
    finally:
        event.remove(engine, "before_cursor_execute", record)
    assert {u["username"]: u["tokens_used"] for u in users} == {"carol": 10, "bob": 10, "alice": 10, "root": 0}
    usage_reads = [st for st in statements if "openrouter_usage" in st]
    assert len(usage_reads) == (len(users) if engine.dialect.name == "postgresql" else 1)
