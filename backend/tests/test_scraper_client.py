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
    "company": {"id": "acme", "name": "ACME"},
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
    assert page.items[0].company.id == "acme" and page.next_cursor == 3
    request = seen[0]
    assert request.url.path == "/v1/postings"
    assert dict(request.url.params) == {"after": "2", "limit": "50", "include_html": "true", "source": "skillshot"}
    assert request.headers["Authorization"] == "Bearer t0k"


def test_categories_and_postings_by_category():
    seen = []

    def handler(request):
        seen.append(request)
        if request.url.path == "/v1/categories":
            return httpx.Response(200, json=[{"key": "engineering", "label": "Software engineering", "count": 7}])
        posting = POSTING | {"role_category": "engineering", "role_category_raw": "Backend"}
        return httpx.Response(200, json={"items": [posting], "next_cursor": 3, "truncated": False})

    client = _client(handler)
    assert [(c.key, c.count) for c in client.categories()] == [("engineering", 7)]
    page = client.postings_by_category(categories=["engineering", "data"], after=1, limit=10, sources=["skillshot"])
    assert (page.items[0].role_category, page.items[0].role_category_raw) == ("engineering", "Backend")
    request = seen[1]
    assert request.url.path == "/v1/postings/by-category"
    assert request.url.params.get_list("category") == ["engineering", "data"]
    assert request.url.params.get_list("source") == ["skillshot"]
    with pytest.raises(ValueError):
        client.postings_by_category(categories=[], after=0, limit=10)


def test_postings_without_a_category_default_to_other():
    page = _client(lambda r: httpx.Response(200, json={"items": [POSTING], "next_cursor": 3})).postings(after=0, limit=1)
    assert page.items[0].role_category == "other"


def test_no_token_sends_no_auth_header():
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"version": "1", "retention_days": 30, "capabilities": {"enrich": True}})

    assert _client(handler).meta().capabilities.enrich is True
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


def test_extract_and_enrich_round_trip():
    def handler(request):
        if request.url.path == "/v1/extract":
            return httpx.Response(200, json={"title": "T", "company": None, "company_raw": "", "description": "D"})
        if request.url.path == "/v1/embeddable":
            return httpx.Response(200, json={"embeddable": True})
        return httpx.Response(200, json={"technologies": [], "interview_steps": []})

    client = _client(handler)
    assert client.extract("https://x").title == "T"
    assert client.embeddable("https://x") is True
    assert client.enrich(3).technologies == []
