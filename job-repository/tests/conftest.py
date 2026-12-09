from __future__ import annotations

import textwrap
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from careervault_job_repository import config, db

INGEST_TOKEN = "ingest-secret"
INGEST = {"Authorization": f"Bearer {INGEST_TOKEN}"}


@pytest.fixture(autouse=True)
def settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """A fresh database and an empty drop-in folder per test; no key, a known ingest token."""
    monkeypatch.setenv("JOB_REPOSITORY_DB", f"sqlite:///{tmp_path / 'repository.db'}")
    monkeypatch.setenv("JOB_REPOSITORY_INGEST_TOKEN", INGEST_TOKEN)
    monkeypatch.setenv("JOB_REPOSITORY_INGEST_TOKEN_FILE", str(tmp_path / "ingest-token"))
    monkeypatch.setenv("JOB_SOURCES_DIR", str(tmp_path / "sources"))
    monkeypatch.setenv("JOB_REPOSITORY_TOKEN", "")
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    monkeypatch.delenv("JOB_REPOSITORY_OPENROUTER_API_KEY", raising=False)
    (tmp_path / "sources").mkdir()
    for cached in (config.get_settings, db.get_engine, db.session_factory):
        cached.cache_clear()
    db.init_db()
    yield config.get_settings()
    for cached in (config.get_settings, db.get_engine, db.session_factory):
        cached.cache_clear()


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
DOMAINS = ("jobs.example.com",)

def fetch_jobs():
    return []

def _field(html, name):
    for line in html.splitlines():
        if line.startswith(name + ":"):
            return line.split(":", 1)[1].strip()
    if name == "title" and "BROKEN" in html:
        raise ValueError("no title")
    return ""

def parse_title(html):
    return _field(html, "title")

def parse_company(html):
    return _field(html, "company")

def parse_description(html):
    return _field(html, "description")
"""


def write_source(directory: Path, key: str = "fake") -> Path:
    path = directory / f"{key}.py"
    path.write_text(textwrap.dedent(FAKE_SOURCE))
    return path


def page(title: str, company: str, description: str = "We need a dev. Salary 10 000 - 12 000 PLN brutto. Remote.") -> str:
    return f"title: {title}\ncompany: {company}\ndescription: {description}\n"


@pytest.fixture
def client(settings):
    from careervault_job_repository.api import create_app

    with TestClient(create_app(settings)) as c:
        yield c
