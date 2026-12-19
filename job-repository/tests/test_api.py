import json

import httpx
import pytest
from fastapi.testclient import TestClient
from pica_jobparse.text.role_category import ROLE_CATEGORIES
from sqlalchemy import func, select

from pica_job_repository import api, safe_fetch
from pica_job_repository.ingest import ingest_posting
from pica_job_repository.llm import OpenRouterClient
from pica_job_repository.store import LlmCall, Posting
from tests.conftest import INGEST, page, write_source

LINK = "https://jobs.example.com/a"
DESCRIPTION = "Recruitment: HR call (30 min), technical interview. Stack: Python, Django. Remote."


@pytest.fixture
def scraped(session, sources_dir):
    write_source(sources_dir, "fake")
    ingest_posting(session, "fake", LINK, page("Dev", "ACME", DESCRIPTION))
    return session.scalar(select(Posting))


def test_meta_and_sources(client):
    meta = client.get("/v1/meta").json()
    assert meta["capabilities"] == {"extract": True, "enrich": False}
    assert meta["retention_days"] == 30 and meta["company_key_version"] == 1
    status = {"name": "Fake board", "last_run_at": "2026-11-30T12:00:00Z", "interval_seconds": 3600}
    assert client.put("/v1/ingest/sources/fake", json=status, headers=INGEST).status_code == 200
    (fake,) = client.get("/v1/sources").json()
    assert (fake["key"], fake["name"], fake["health"], fake["interval_seconds"]) == ("fake", "Fake board", "healthy", 3600)
    assert fake["last_run_at"].endswith(("+00:00", "Z"))


def test_token_is_required_when_set(client, settings, monkeypatch):
    monkeypatch.setattr(settings, "token", "s3cret")
    assert client.get("/v1/meta").status_code == 401
    assert client.get("/v1/meta", headers={"Authorization": "Bearer nope"}).status_code == 401
    assert client.get("/v1/meta", headers={"Authorization": "Bearer s3cret"}).status_code == 200
    assert client.get("/healthz").status_code == 200


def test_api_docs_are_hidden_when_a_token_is_set(client, settings):
    assert client.get("/v1/docs").status_code == 200 and client.get("/v1/openapi.json").status_code == 200
    with TestClient(api.create_app(settings.model_copy(update={"token": "s3cret"}))) as protected:
        assert protected.get("/v1/docs").status_code == 404
        assert protected.get("/v1/openapi.json").status_code == 404


def test_postings_feed(client, scraped):
    body = client.get("/v1/postings").json()
    assert body["truncated"] is False and body["next_cursor"] == scraped.id
    (item,) = body["items"]
    assert item["title"] == "Dev" and item["source"] == "fake" and item["work_mode"] == "remote"
    assert item["company"] == {"id": "acme", "name": "ACME"}
    assert item["html"] is None and item["enrichment"] is None
    assert client.get("/v1/postings", params={"include_html": 1}).json()["items"][0]["html"]
    assert client.get("/v1/postings", params={"after": scraped.id}).json()["items"] == []
    assert client.get("/v1/postings", params={"source": "other"}).json()["items"] == []


def test_extract(client, monkeypatch, sources_dir):
    write_source(sources_dir, "fake")
    monkeypatch.setattr(safe_fetch, "fetch_public_html", lambda url: page("Dev", "ACME", DESCRIPTION * 3))
    body = client.post("/v1/extract", json={"url": "https://jobs.example.com/x"}).json()
    assert body["title"] == "Dev" and body["company"] == {"id": "acme", "name": "ACME"}
    assert body["source"] == "Fake board"
    assert body["work_mode"] == "remote"

    def unsafe(url):
        raise safe_fetch.UnsafeURLError("private address")

    monkeypatch.setattr(safe_fetch, "fetch_public_html", unsafe)
    assert client.post("/v1/extract", json={"url": "http://127.0.0.1/"}).status_code == 422


def test_embeddable(client, monkeypatch):
    def answer(result):
        def fetch(url):
            if isinstance(result, Exception):
                raise result
            return httpx.URL(url), httpx.Headers(result)

        monkeypatch.setattr(safe_fetch, "fetch_public_headers", fetch)
        return client.post("/v1/embeddable", json={"url": "https://jobs.example.com/x"})

    assert answer({}).json() == {"embeddable": True}
    assert answer({"x-frame-options": "DENY"}).json() == {"embeddable": False}
    assert answer(safe_fetch.FetchError("boom")).json() == {"embeddable": False}
    assert answer(safe_fetch.UnsafeURLError("private address")).status_code == 422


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
    from pica_job_repository.enrich import enrich_posting

    monkeypatch.setattr(settings, "openrouter_api_key", "sk-test")
    enrich_posting(session, scraped, OpenRouterClient(session, settings, transport=_openrouter([])))
    assert session.scalar(select(func.count()).select_from(LlmCall).where(LlmCall.status == "ok")) == 4


def test_timestamps_are_utc(client, scraped):
    item = client.get("/v1/postings").json()["items"][0]
    assert item["first_seen_at"].endswith(("+00:00", "Z"))


def test_postings_carry_their_role_category(client, scraped):
    (item,) = client.get("/v1/postings").json()["items"]
    assert (item["role_category"], item["role_category_raw"]) == ("engineering", None)  # "Dev"


def test_categories_lists_every_category_with_counts(client, scraped):
    categories = client.get("/v1/categories").json()
    assert [c["key"] for c in categories] == list(ROLE_CATEGORIES)
    counts = {c["key"]: c["count"] for c in categories}
    assert counts["engineering"] == 1 and sum(counts.values()) == 1
    assert all(c["label"] for c in categories)


def test_postings_by_category(client, session, scraped):
    ingest_posting(session, "fake", "https://jobs.example.com/b", page("QA Engineer", "ACME"))
    qa = session.scalar(select(Posting).where(Posting.role_category == "qa"))
    body = client.get("/v1/postings/by-category", params={"category": "qa"}).json()
    assert [i["id"] for i in body["items"]] == [qa.id] and body["next_cursor"] == qa.id
    several = client.get("/v1/postings/by-category", params=[("category", "qa"), ("category", "engineering")]).json()
    assert [i["id"] for i in several["items"]] == [scraped.id, qa.id]
    assert client.get("/v1/postings/by-category", params={"category": "qa", "after": qa.id}).json()["items"] == []
    assert client.get("/v1/postings/by-category", params={"category": "qa", "source": "other"}).json()["items"] == []


def test_postings_by_category_rejects_unknown_or_missing_categories(client):
    assert client.get("/v1/postings/by-category", params={"category": "wizardry"}).status_code == 422
    assert client.get("/v1/postings/by-category").status_code == 422


def test_category_endpoints_need_the_token(client, settings, monkeypatch):
    monkeypatch.setattr(settings, "token", "s3cret")
    assert client.get("/v1/categories").status_code == 401
    assert client.get("/v1/postings/by-category", params={"category": "qa"}).status_code == 401
