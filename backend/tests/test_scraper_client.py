"""``ScraperClient``: the HTTP side of the feed (auth header, params, errors)."""

import json

import httpx
import pytest

from app.config import Settings
from app.integrations.scraper import ScraperClient, ScraperError, ScraperUnavailable

POSTING = {
    "id": 3,
    "source": "skillshot",
    "link": "https://x.example/3",
    "title": "Dev",
    "company": {"id": 1, "name": "ACME", "normalized_name": "acme", "aliases": []},
    "company_raw": "ACME",
    "description": "d",
    "salary": None,
    "work_mode": None,
    "first_seen_at": "2026-11-30T10:00:00Z",
    "last_seen_at": "2026-11-30T10:00:00Z",
    "enrichment": None,
    "html": None,
    "something_new": "ignored",
}


def _client(handler, **settings):
    return ScraperClient(
        Settings(cors_origins=[], scraper_url="http://scraper:8100/", **settings), transport=httpx.MockTransport(handler)
    )


def test_postings_sends_params_and_token():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"items": [POSTING], "next_cursor": 3, "truncated": False})

    page = _client(handler, scraper_token="t0k").postings(after=2, limit=50, sources=["skillshot"], include_html=True)
    assert page.items[0].company.name == "ACME" and page.next_cursor == 3
    request = seen[0]
    assert request.url.path == "/v1/postings"
    assert dict(request.url.params) == {"after": "2", "limit": "50", "include_html": "true", "source": "skillshot"}
    assert request.headers["Authorization"] == "Bearer t0k"


def test_no_token_sends_no_auth_header():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"version": "1", "retention_days": 30, "capabilities": {"run_now": True}})

    assert _client(handler).meta().capabilities.run_now is True
    assert "Authorization" not in seen[0].headers


@pytest.mark.parametrize(
    ("response", "error"),
    [
        (httpx.Response(401, json={"detail": "invalid or missing bearer token"}), ScraperError),
        (httpx.Response(503, json={"detail": "not configured"}), ScraperUnavailable),
        (httpx.Response(200, text="not json"), ScraperError),
        (httpx.Response(200, json={"unexpected": True}), ScraperError),
    ],
)
def test_errors_are_scraper_errors(response, error):
    with pytest.raises(error) as info:
        _client(lambda request: response).meta()
    if response.status_code >= 400:
        assert info.value.status_code == response.status_code
        assert info.value.detail == json.loads(response.content)["detail"]


def test_unreachable_scraper():
    def handler(request):
        raise httpx.ConnectError("refused")

    with pytest.raises(ScraperError, match="unreachable"):
        _client(handler).sources()


def test_resolve_extract_and_enrich_round_trip():
    def handler(request):
        body = json.loads(request.content) if request.content else None
        if request.url.path == "/v1/companies/resolve":
            return httpx.Response(200, json={"id": 9, "name": body["name"]})
        if request.url.path == "/v1/extract":
            return httpx.Response(200, json={"title": "T", "company": None, "company_raw": "", "description": "D"})
        return httpx.Response(200, json={"technologies": [], "interview_steps": []})

    client = _client(handler)
    assert client.resolve_company("ACME").id == 9
    assert client.extract("https://x").title == "T"
    assert client.enrich(3).technologies == []
