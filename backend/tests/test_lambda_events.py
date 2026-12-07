"""``POST /_lambda/event`` on the worker and admin Lambdas, and the origin check on the API
Lambda (``app.api.routes.lambda_events``, ``app.main``)."""

import json
import os
import secrets

import pytest
from fastapi.testclient import TestClient
from rq.job import JobStatus
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

from app.api.routes import lambda_events
from app.config import get_settings
from app.lambda_jobs import LambdaQueue
from app.main import create_app
from tests.conftest import sign_up

TEST_ADMIN_DATABASE_URL = os.getenv("TEST_ADMIN_DATABASE_URL")
"""A superuser's connection to the test Postgres server, for ``bootstrap`` (CI sets it)."""


def double(x):
    return 2 * x


def boom():
    raise ValueError("no luck")


@pytest.fixture
def lambda_app(monkeypatch, engine):
    """``lambda_app("worker", ORIGIN_VERIFY=...)``: the app as that Lambda builds it."""

    def build(role: str, **env: str) -> TestClient:
        monkeypatch.setenv("LAMBDA_ROLE", role)
        for name, value in env.items():
            monkeypatch.setenv(name, value)
        get_settings.cache_clear()
        return TestClient(create_app())

    return build


def _record(message_id: str, body: str) -> dict:
    return {"messageId": message_id, "body": body, "eventSource": "aws:sqs"}


def test_the_worker_runs_what_sqs_delivers(lambda_app):
    sent = []
    queue = LambdaQueue("jobs", sent.append)
    queue.enqueue(double, 21, job_id="ok")
    queue.enqueue(boom, job_id="bad")
    worker = lambda_app("worker")

    records = [_record("m1", json.dumps(sent[0])), _record("m2", json.dumps(sent[1])), _record("m3", "not json")]
    res = worker.post("/_lambda/event", json={"Records": records})

    # A job that raised is done (failed); only the message that couldn't be read goes back.
    assert res.status_code == 200 and res.json() == {"batchItemFailures": [{"itemIdentifier": "m3"}]}
    assert queue.fetch_job("ok").return_value() == 42
    assert queue.fetch_job("bad").get_status() == JobStatus.FAILED


def test_each_function_takes_only_its_own_events(lambda_app):
    worker = lambda_app("worker")
    assert worker.post("/_lambda/event", json={"action": "migrate"}).status_code == 400
    admin = lambda_app("admin")
    assert admin.post("/_lambda/event", json={"Records": []}).status_code == 400
    assert admin.post("/_lambda/event", json={"action": "nope"}).status_code == 400


def test_the_api_and_self_hosted_have_no_event_route(client, lambda_app):
    assert client.post("/_lambda/event", json={"action": "migrate"}).status_code in (404, 405)
    api = lambda_app("api")
    assert api.post("/_lambda/event", json={"action": "migrate"}).status_code in (404, 405)


def test_admin_migrates(lambda_app):
    assert lambda_app("admin").post("/_lambda/event", json={"action": "migrate"}).json() == {"migrated": True}


def test_admin_reports_kpis(lambda_app, fake_queue, monkeypatch):
    monkeypatch.setattr("app.queue.get_queue", lambda: fake_queue)
    body = lambda_app("admin").post("/_lambda/event", json={"action": "kpis"}).json()
    assert body["kpis"]["Accounts"] == 0 and "Accounts" in body["report"]


def test_admin_lists_tenants_and_sets_plans(managed, lambda_app):
    sign_up("alice")
    admin = lambda_app("admin", MULTITENANT="true")

    listed = admin.post("/_lambda/event", json={"action": "tenants", "args": ["list"]}).json()["tenants"]
    assert [(t["username"], t["plan"]) for t in listed] == [("alice", "free")]

    res = admin.post("/_lambda/event", json={"action": "tenants", "args": ["set-plan", "alice", "unlimited"]})
    assert res.json() == {"username": "alice", "plan": "unlimited"}
    listed = admin.post("/_lambda/event", json={"action": "tenants", "args": ["list"]}).json()["tenants"]
    assert listed[0]["plan"] == "unlimited"
    assert (
        admin.post("/_lambda/event", json={"action": "tenants", "args": ["set-plan", "nobody", "free"]}).status_code == 400
    )
    assert admin.post("/_lambda/event", json={"action": "tenants", "args": []}).status_code == 400


def test_requests_must_come_through_cloudfront(lambda_app):
    api = lambda_app("api", ORIGIN_VERIFY="s3cret")
    assert api.get("/api/health").status_code == 200  # health checks stay open
    assert api.get("/api/nope").status_code == 403
    assert api.get("/api/nope", headers={"x-origin-verify": "wrong"}).status_code == 403
    assert api.get("/api/nope", headers={"x-origin-verify": "s3cret"}).status_code == 404


def test_master_credentials_come_from_the_rds_secret(monkeypatch):
    class Secrets:
        def get_secret_value(self, SecretId):  # noqa: N803 (boto3's name)
            assert SecretId == "arn:aws:secretsmanager:eu-central-1:1:secret:rds!cluster"
            return {"SecretString": json.dumps({"username": "pica_admin", "password": "p@ss"})}

    monkeypatch.setenv("MASTER_SECRET_ARN", "arn:aws:secretsmanager:eu-central-1:1:secret:rds!cluster")
    assert lambda_events._master_credentials(Secrets()) == ("pica_admin", "p@ss")


def test_bootstrap_needs_both_passwords(monkeypatch):
    monkeypatch.delenv("APP_DB_PASSWORD", raising=False)
    monkeypatch.setenv("SCRAPER_DB_PASSWORD", "x")
    with pytest.raises(Exception, match="APP_DB_PASSWORD"):
        lambda_events.bootstrap(admin_url="postgresql+psycopg://unused/postgres")


@pytest.mark.skipif(not TEST_ADMIN_DATABASE_URL, reason="needs TEST_ADMIN_DATABASE_URL (a Postgres superuser)")
def test_bootstrap_creates_ordinary_roles_and_their_databases(monkeypatch):
    # The test role's own password, so the suite's connections keep working.
    monkeypatch.setenv("APP_DB_PASSWORD", "careervault")
    scraper_password = secrets.token_urlsafe(16)
    monkeypatch.setenv("SCRAPER_DB_PASSWORD", scraper_password)

    lambda_events.bootstrap(admin_url=TEST_ADMIN_DATABASE_URL)
    again = lambda_events.bootstrap(admin_url=TEST_ADMIN_DATABASE_URL)["done"]
    assert again == ["updated role careervault", "updated role scraper"]  # idempotent

    admin = create_engine(TEST_ADMIN_DATABASE_URL, poolclass=NullPool)
    with admin.connect() as conn:
        roles = conn.execute(
            text(
                "SELECT rolname, rolsuper, rolbypassrls, rolcreatedb, rolcreaterole FROM pg_roles"
                " WHERE rolname IN ('careervault', 'scraper') ORDER BY rolname"
            )
        ).all()
        owners = dict(
            conn.execute(
                text("SELECT datname, pg_get_userbyid(datdba) FROM pg_database WHERE datname IN ('careervault', 'scraper')")
            ).all()
        )
    admin.dispose()
    assert roles == [("careervault", False, False, False, False), ("scraper", False, False, False, False)]
    assert owners == {"careervault": "careervault", "scraper": "scraper"}

    url = TEST_ADMIN_DATABASE_URL.rsplit("@", 1)[1].rsplit("/", 1)[0]
    scraper = create_engine(f"postgresql+psycopg://scraper:{scraper_password}@{url}/scraper", poolclass=NullPool)
    with scraper.connect() as conn:
        assert conn.execute(text("SELECT current_user")).scalar() == "scraper"
    scraper.dispose()
    stranger = create_engine(f"postgresql+psycopg://scraper:{scraper_password}@{url}/careervault", poolclass=NullPool)
    with pytest.raises(Exception, match="permission denied"):
        stranger.connect()
    stranger.dispose()
