"""``extract_technologies`` through the app's ``OpenRouterService`` and ``match_technologies``.

The extraction and key logic is tested in ``packages/jobparse/tests``."""

import json

import httpx
import pytest

from app.config import Settings
from app.services.openrouter import OpenRouterService
from app.services.technologies import match_technologies
from app.tasks.parse.parse import extract_technologies

TEXT = (
    "We are looking for a Backend Developer. Requirements: Python 3.11, Django, "
    "PostgreSQL (Postgres 15), Docker, k8s. Nice to have: React.js, AWS. "
    "Experience with Google products is a plus. Agile/Scrum."
)


@pytest.fixture
def chat(db_session):
    state = {"reply": {"technologies": []}, "calls": 0}

    def handle(request: httpx.Request) -> httpx.Response:
        state["calls"] += 1
        reply = state["reply"]
        content = reply if isinstance(reply, str) else json.dumps(reply)
        return httpx.Response(
            200,
            json={
                "id": "c",
                "model": "m",
                "choices": [{"message": {"role": "assistant", "content": content}}],
                "usage": {"cost": 0.001},
            },
        )

    settings = Settings(openrouter_api_key="sk-test", cors_origins=[])
    state["service"] = OpenRouterService(db_session, settings, transport=httpx.MockTransport(handle))
    return state


def _t(name, evidence):
    return {"name": name, "evidence": evidence}


def test_grounded_technologies_are_kept_and_deduplicated(chat):
    chat["reply"] = {
        "technologies": [
            _t("Python", "Python 3.11"),
            _t("Django", "Django,"),
            _t("PostgreSQL", "PostgreSQL"),
            _t("PostgreSQL", "Postgres 15"),  # duplicate -> dropped
            _t("Docker", "Docker"),
            _t("k8s", "Docker, k8s."),
            _t("React.js", "React.js"),
            _t("ReactJS", "React.js"),  # same key -> dropped
            _t("AWS", "AWS"),
        ]
    }
    result = extract_technologies(chat["service"], TEXT)
    assert [t["key"] for t in result] == [
        "python",
        "django",
        "postgresql",
        "docker",
        "k8s",
        "react",
        "aws",
    ]
    assert result[0] == {"name": "Python", "key": "python"}


def test_match_technologies_against_work_history():
    job = [
        {"name": "React", "key": "react"},
        {"name": "PostgreSQL", "key": "postgresql"},
        {"name": "Rust", "key": "rust"},
    ]
    match = match_technologies(job, [["ReactJS", "Python"], ["PostgreSQL 14"]])
    assert match.matched == ["React", "PostgreSQL"]
    assert match.missing == ["Rust"]
    assert match.ratio == pytest.approx(2 / 3)
    assert match_technologies(None, []).ratio is None
