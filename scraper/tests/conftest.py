from __future__ import annotations

import json
import textwrap
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from careervault_scraper import config, db, repository

INGEST_TOKEN = "ingest-secret"


@pytest.fixture(autouse=True)
def settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """A fresh database and an empty drop-in folder per test; no scheduler."""
    monkeypatch.setenv("SCRAPER_DB", f"sqlite:///{tmp_path / 'scraper.db'}")
    monkeypatch.setenv("JOB_SOURCES_DIR", str(tmp_path / "sources"))
    monkeypatch.setenv("SCRAPER_SCHEDULER_ENABLED", "false")
    monkeypatch.setenv("SCRAPER_ADMIN_TOKEN", "")
    monkeypatch.setenv("SCRAPER_REPOSITORY_URL", "http://repository.test")
    monkeypatch.setenv("SCRAPER_INGEST_TOKEN", INGEST_TOKEN)
    (tmp_path / "sources").mkdir()
    for cached in (config.get_settings, db.get_engine, db.session_factory):
        cached.cache_clear()
    db.init_db()
    yield config.get_settings()
    for cached in (config.get_settings, db.get_engine, db.session_factory):
        cached.cache_clear()


class FakeRepository:
    """The job repository's ingest API, in memory: ``pages`` by link, ``sources`` by key."""

    def __init__(self) -> None:
        self.pages: dict[str, str] = {}
        self.sources: dict[str, dict] = {}
        self.down = False
        self.duplicate_html: set[str] = set()
        self.failing_html: set[str] = set()

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("repository down", request=request)
        if request.headers.get("Authorization") != f"Bearer {INGEST_TOKEN}":
            return httpx.Response(401)
        body = json.loads(request.content)
        path = request.url.path
        if request.method == "PUT":
            self.sources[path.rsplit("/", 1)[1]] = body
            return httpx.Response(200, json={})
        if path.endswith("/seen"):
            return httpx.Response(200, json={"unknown": [link for link in body["links"] if link not in self.pages]})
        if body["html"] in self.failing_html:
            return httpx.Response(500)
        if body["html"] in self.duplicate_html:
            return httpx.Response(200, json={"status": "duplicate", "id": None})
        status = "known" if body["link"] in self.pages else "new"
        self.pages[body["link"]] = body["html"]
        return httpx.Response(200, json={"status": status, "id": len(self.pages)})


@pytest.fixture(autouse=True)
def repo(settings, monkeypatch: pytest.MonkeyPatch) -> FakeRepository:
    fake = FakeRepository()
    client = repository.RepositoryClient(settings, transport=httpx.MockTransport(fake))
    monkeypatch.setattr(repository, "get_client", lambda: client)
    return fake


@pytest.fixture(autouse=True)
def no_page_delay(monkeypatch: pytest.MonkeyPatch):
    """Tests do not pace job-page fetches."""
    from careervault_scraper import pipeline

    monkeypatch.setattr(pipeline, "PAGE_DELAY", 0)


@pytest.fixture
def session():
    with db.session_factory()() as s:
        yield s


@pytest.fixture
def sources_dir(tmp_path) -> Path:
    return tmp_path / "sources"


FAKE_SOURCE = """
NAME = "Fake board"
URL = "https://jobs.example.com/"
LINKS = {links!r}

def fetch_jobs():
    return [{{"link": link}} for link in LINKS]

def parse_title(html):
    return ""

def parse_company(html):
    return ""

def parse_description(html):
    return ""
"""


def write_source(directory: Path, key: str = "fake", links: list[str] | None = None) -> Path:
    path = directory / f"{key}.py"
    path.write_text(textwrap.dedent(FAKE_SOURCE.format(links=links or [])))
    return path


@pytest.fixture
def client(settings):
    from careervault_scraper.api import create_app

    with TestClient(create_app(settings)) as c:
        yield c
