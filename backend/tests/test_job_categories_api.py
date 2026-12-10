"""``/api/job-categories``: the opt-in role categories, their fit scores and the sync they start."""

import json

import httpx
from careervault_jobparse.text.role_category import ROLE_CATEGORIES
from sqlalchemy import select

from app.config import Settings, get_settings
from app.db import get_session
from app.main import app
from app.models import JobCategorySettings, OpenRouterUsage
from app.services.openrouter import OpenRouterService, get_openrouter

BASE = "/api/job-categories"
WORK_HISTORY = "/api/work-history"


def _mock_jev(seen, *, status=200, scores=None):
    scores = scores or {"engineering": 0.91, "data": 0.4}

    def handle(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append(body)
        if status != 200:
            return httpx.Response(status, json={"error": {"message": "boom"}})
        answers = {name: {"type": "noul", "noul": scores.get(name, 0.05)} for name in body["questions"]}
        return httpx.Response(
            200,
            json={"id": "gen-1", "model": "typesafe/jev-1.14", "answers": answers, "usage": {"cost": 0.001}},
        )

    settings = Settings(openrouter_api_key="sk-test", cors_origins=[])
    transport = httpx.MockTransport(handle)
    override = app.dependency_overrides[get_session]

    def override_openrouter():
        for session in override():
            yield OpenRouterService(session, settings, transport=transport)

    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_openrouter] = override_openrouter


def _add_entry(client, role="Backend developer"):
    res = client.post(WORK_HISTORY, json={"date_start": "2020-01-01", "employer": "Acme", "role": role, "tech": ["python"]})
    assert res.status_code == 201, res.text


def test_without_work_history_there_are_no_scores_and_no_llm_call(client, scraper):
    seen = []
    _mock_jev(seen)
    scraper.add_posting(role_category="engineering")
    scraper.add_posting(role_category="engineering")

    body = client.get(BASE).json()

    assert body["selected"] is None and body["has_work_history"] is False and body["score_error"] is None
    assert [c["key"] for c in body["categories"]] == list(ROLE_CATEGORIES)
    assert body["categories"][0] == {"key": "engineering", "label": "Software engineering", "count": 2, "score": None}
    assert seen == []


def test_scores_come_from_one_jev_call_and_are_cached(client, db_session):
    seen = []
    _mock_jev(seen)
    _add_entry(client)

    body = client.get(BASE).json()

    scores = {c["key"]: c["score"] for c in body["categories"]}
    assert scores["engineering"] == 0.91 and scores["data"] == 0.4 and scores["sales"] == 0.05
    assert body["has_work_history"] is True
    assert len(seen) == 1
    assert set(seen[0]["questions"]) == set(ROLE_CATEGORIES)
    assert seen[0]["state"]["work_history"][0]["employer"] == "Acme"
    assert db_session.scalar(select(OpenRouterUsage.source)) == "services.job_categories"

    client.get(BASE)
    assert len(seen) == 1  # cached

    _add_entry(client, role="Data analyst")  # the history changed: scored again
    client.get(BASE)
    assert len(seen) == 2


def test_a_failed_llm_call_leaves_the_scores_empty(client):
    seen = []
    _mock_jev(seen, status=500)
    _add_entry(client)

    body = client.get(BASE).json()

    assert body["has_work_history"] is True and body["score_error"]
    assert all(c["score"] is None for c in body["categories"])


def test_unreachable_repository_still_lists_the_categories(client, scraper):
    scraper.down = True
    body = client.get(BASE).json()
    assert len(body["categories"]) == len(ROLE_CATEGORIES)
    assert all(c["count"] is None for c in body["categories"])


def test_saving_new_categories_starts_a_sync(client, fake_queue, db_session):
    res = client.put(BASE, json={"selected": ["data", "engineering", "data"]})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["selected"] == ["engineering", "data"]  # deduplicated, catalogue order
    assert body["sync_job_id"]
    assert [job.func_name for job in fake_queue.jobs] == ["app.tasks.ingest.ingest_postings"]

    res = client.put(BASE, json={"selected": ["engineering"]})  # only removed one
    assert res.json()["sync_job_id"] is None and len(fake_queue.jobs) == 1  # no second sync
    assert db_session.scalar(select(JobCategorySettings.selected)) == ["engineering"]


def test_skipping_saves_an_empty_selection(client, fake_queue):
    body = client.put(BASE, json={"selected": []}).json()
    assert body["selected"] == [] and body["sync_job_id"] is None
    assert fake_queue.jobs == []
    assert client.get(BASE).json()["selected"] == []


def test_unknown_categories_are_rejected(client):
    assert client.put(BASE, json={"selected": ["astronaut"]}).status_code == 422
