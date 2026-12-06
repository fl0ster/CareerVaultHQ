"""Error reports (``app.observability``), browser errors (``POST /api/client-errors``) and
the readiness check (``GET /api/health/ready``)."""

import logging
import sys

import pytest
from rq import Worker

from app import observability
from app.api import rate_limit
from app.config import Settings
from app.tenancy import tenant_context
from tests.conftest import sign_up

DSN = "https://key@o1.ingest.de.sentry.io/1"


def test_no_reports_without_a_dsn():
    assert observability.init_sentry("api", Settings(cors_origins=[])) is False


def test_no_reports_without_the_sdk(monkeypatch, caplog):
    monkeypatch.setitem(sys.modules, "sentry_sdk", None)
    assert observability.init_sentry("api", Settings(cors_origins=[], sentry_dsn=DSN)) is False
    assert "not installed" in caplog.text


def test_reports_keep_personal_data_out(monkeypatch):
    sentry_sdk = pytest.importorskip("sentry_sdk")
    seen = {}
    monkeypatch.setattr(sentry_sdk, "init", lambda **options: seen.update(options))
    monkeypatch.setattr(sentry_sdk, "set_tag", lambda key, value: seen.setdefault("tags", {}).update({key: value}))

    settings = Settings(cors_origins=[], sentry_dsn=DSN, app_version="abc123", sentry_environment="staging")
    assert observability.init_sentry("worker", settings) is True

    assert (seen["dsn"], seen["release"], seen["environment"]) == (DSN, "abc123", "staging")
    assert seen["data_collection"]["user_info"] is False
    assert seen["data_collection"]["stack_frame_variables"] is False
    assert seen["data_collection"]["http_bodies"] == []
    assert seen["before_send"] is observability.scrub
    assert seen["tags"] == {"component": "worker"}


def test_scrub_drops_what_identifies_the_user():
    event = {
        "request": {
            "url": "https://pica.example/api/jobs",
            "cookies": {"session": "s"},
            "data": {"cv": "text"},
            "query_string": "q=me",
            "headers": {"Cookie": "s", "Authorization": "Bearer x", "X-Forwarded-For": "1.2.3.4", "User-Agent": "UA"},
        },
        "user": {"ip_address": "1.2.3.4"},
        "tags": {"component": "api"},
    }
    with tenant_context("tenant-1"):
        scrubbed = observability.scrub(event)
    assert scrubbed["request"] == {"url": "https://pica.example/api/jobs", "headers": {"User-Agent": "UA"}}
    assert "user" not in scrubbed
    assert scrubbed["tags"] == {"component": "api", "tenant": observability.tenant_tag("tenant-1")}
    assert observability.tenant_tag("tenant-1") != "tenant-1" and len(observability.tenant_tag("tenant-1")) == 12


# --- browser errors --------------------------------------------------------------------

ERROR = {"message": "TypeError: x is undefined", "stack": "at Jobs (Jobs.tsx:12)", "page": "#/jobs"}


def test_browser_errors_are_logged_at_error(managed, caplog, monkeypatch):
    monkeypatch.setattr(rate_limit.time, "time", lambda: 2_000_000.0)
    alice = sign_up("alice")
    with caplog.at_level(logging.ERROR, logger="app.api.routes.client_errors"):
        assert alice.post("/api/client-errors", json=ERROR).status_code == 204
        long = alice.post("/api/client-errors", json={"message": "x" * 10_000})
    assert long.status_code == 204
    first, second = caplog.records
    assert first.levelno == logging.ERROR
    assert first.getMessage() == "Browser error on #/jobs: TypeError: x is undefined\nat Jobs (Jobs.tsx:12)"
    assert len(second.getMessage()) < 4_100

    assert {alice.post("/api/client-errors", json=ERROR).status_code for _ in range(18)} == {204}
    assert alice.post("/api/client-errors", json=ERROR).status_code == 429


def test_browser_errors_need_a_sign_in_and_the_managed_service(client, managed):
    from fastapi.testclient import TestClient

    from app.main import app

    assert TestClient(app, base_url="https://testserver").post("/api/client-errors", json=ERROR).status_code == 401


def test_self_hosted_does_not_collect_browser_errors(client):
    assert client.post("/api/client-errors", json=ERROR).status_code == 404


# --- readiness -------------------------------------------------------------------------


def test_ready_needs_a_live_worker(client, fake_queue):
    assert client.get("/api/health/ready").status_code == 503
    assert client.get("/api/health/ready").json() == {"status": "unavailable"}
    Worker([fake_queue], connection=fake_queue.connection).register_birth()
    assert client.get("/api/health/ready").json() == {"status": "ok"}


def test_ready_without_redis(client, fake_queue, monkeypatch):
    Worker([fake_queue], connection=fake_queue.connection).register_birth()

    def down():
        raise ConnectionError("redis is down")

    monkeypatch.setattr(fake_queue.connection, "ping", down)
    assert client.get("/api/health/ready").status_code == 503
