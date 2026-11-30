import json

import httpx
import pytest
from sqlalchemy import func, select

from careervault_scraper import api, safe_fetch
from careervault_scraper.catalog import sync_sources
from careervault_scraper.llm import OpenRouterClient
from careervault_scraper.pipeline import run_source
from careervault_scraper.store import LlmCall, Posting
from tests.conftest import page, write_source

LINK = "https://jobs.example.com/a"
DESCRIPTION = "Recruitment: HR call (30 min), technical interview. Stack: Python, Django. Remote."


@pytest.fixture
def scraped(session, sources_dir):
    write_source(sources_dir, "fake", [LINK])
    sync_sources(session)
    run_source(session, "fake", fetch_page=lambda link: page("Dev", "ACME", DESCRIPTION))
    return session.scalar(select(Posting))


def test_meta_and_sources(client, sources_dir):
    write_source(sources_dir, "fake")
    meta = client.get("/v1/meta").json()
    assert meta["capabilities"] == {"run_now": True, "extract": True, "enrich": False}
    assert meta["retention_days"] == 30
    keys = {s["key"]: s for s in client.get("/v1/sources").json()}
    assert keys["fake"]["health"] == "unknown" and keys["fake"]["name"] == "Fake board"


def test_token_is_required_when_set(client, settings, monkeypatch):
    monkeypatch.setattr(settings, "token", "s3cret")
    assert client.get("/v1/meta").status_code == 401
    assert client.get("/v1/meta", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert client.get("/v1/meta", headers={"Authorization": "Bearer s3cret"}).status_code == 200
    assert client.get("/healthz").status_code == 200


def test_postings_feed(client, scraped):
    body = client.get("/v1/postings").json()
    assert body["truncated"] is False and body["next_cursor"] == scraped.id
    (item,) = body["items"]
    assert item["title"] == "Dev" and item["source"] == "fake" and item["work_mode"] == "remote"
    assert item["company"]["name"] == "ACME" and [a["alias"] for a in item["company"]["aliases"]] == ["ACME"]
    assert item["company"]["aliases"][0]["match_kind"] == "new" and item["company"]["aliases"][0]["source"] == "fake"
    assert item["html"] is None and item["enrichment"] is None
    assert client.get("/v1/postings", params={"include_html": 1}).json()["items"][0]["html"]
    assert client.get("/v1/postings", params={"after": scraped.id}).json()["items"] == []
    assert client.get("/v1/postings", params={"source": "other"}).json()["items"] == []


def test_run_now(client, sources_dir, settings, monkeypatch):
    write_source(sources_dir, "fake")
    client.get("/v1/sources")
    assert client.post("/v1/sources/fake/run").status_code == 202
    assert client.post("/v1/sources/nope/run").status_code == 404
    monkeypatch.setattr(settings, "allow_run_now", False)
    assert client.post("/v1/sources/fake/run").status_code == 403


def test_companies_and_resolve(client):
    resolved = client.post("/v1/companies/resolve", json={"name": "Techland Sp. z o.o."}).json()
    again = client.post("/v1/companies/resolve", json={"name": "TECHLAND sp. z o.o."}).json()
    assert resolved == again
    assert client.post("/v1/companies/resolve", json={"name": " . "}).status_code == 422
    body = client.get("/v1/companies").json()
    assert [c["id"] for c in body["items"]] == [resolved["id"]]
    assert client.get("/v1/companies", params={"after": body["next_cursor"]}).json()["items"] == []


def test_extract(client, monkeypatch, sources_dir):
    write_source(sources_dir, "fake")
    monkeypatch.setattr(safe_fetch, "fetch_public_html", lambda url: page("Dev", "ACME", DESCRIPTION * 3))
    body = client.post("/v1/extract", json={"url": "https://jobs.example.com/x"}).json()
    assert body["title"] == "Dev" and body["company"]["name"] == "ACME" and body["source"] == "Fake board"
    assert body["work_mode"] == "remote"

    def unsafe(url):
        raise safe_fetch.UnsafeURLError("private address")

    monkeypatch.setattr(safe_fetch, "fetch_public_html", unsafe)
    assert client.post("/v1/extract", json={"url": "http://127.0.0.1/"}).status_code == 422


def _openrouter(calls):
    def handle(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        if request.url.path.endswith("/decisions"):
            (name,) = body["questions"]
            calls.append(name)
            return httpx.Response(200, json={"id": "d", "answers": {name: {"type": "noul", "noul": 0.9}}})
        calls.append("chat")
        prompt = body["messages"][-1]["content"]
        if "technologies" in prompt:
            reply = {"technologies": [{"name": "Python", "evidence": "Python"}, {"name": "Django", "evidence": "Django"}]}
        else:
            reply = {"steps": [{"title": "HR call", "duration_minutes": 30}, {"title": "Technical interview"}]}
        return httpx.Response(200, json={"id": "c", "choices": [{"message": {"content": json.dumps(reply)}}]})

    return httpx.MockTransport(handle)


def test_enrich_is_computed_once_and_served_in_feed(client, scraped, settings, monkeypatch):
    assert client.post(f"/v1/postings/{scraped.id}/enrich").status_code == 503
    monkeypatch.setattr(settings, "openrouter_api_key", "sk-test")
    calls: list[str] = []
    client.app.dependency_overrides[api.get_llm] = lambda: OpenRouterClient(
        next(api.get_session()), settings, transport=_openrouter(calls)
    )
    first = client.post(f"/v1/postings/{scraped.id}/enrich").json()
    assert first["technologies"] == [{"name": "Python", "key": "python"}, {"name": "Django", "key": "django"}]
    assert [s["title"] for s in first["interview_steps"]] == ["HR call", "Technical interview"]
    n = len(calls)
    assert client.post(f"/v1/postings/{scraped.id}/enrich").json() == first
    assert len(calls) == n  # cached: no new LLM calls
    assert client.get("/v1/postings").json()["items"][0]["enrichment"] == first
    assert client.post("/v1/postings/999/enrich").status_code == 404


def test_llm_calls_are_logged(scraped, session, settings, monkeypatch):
    from careervault_scraper.enrich import enrich_posting

    monkeypatch.setattr(settings, "openrouter_api_key", "sk-test")
    enrich_posting(session, scraped, OpenRouterClient(session, settings, transport=_openrouter([])))
    assert session.scalar(select(func.count()).select_from(LlmCall).where(LlmCall.status == "ok")) == 4


def test_timestamps_are_utc(client, scraped):
    item = client.get("/v1/postings").json()["items"][0]
    assert item["first_seen_at"].endswith(("+00:00", "Z"))
    source = next(s for s in client.get("/v1/sources").json() if s["key"] == "fake")
    assert source["last_run_at"].endswith(("+00:00", "Z"))
