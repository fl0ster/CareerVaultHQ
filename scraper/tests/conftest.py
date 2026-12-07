from __future__ import annotations

import os
import textwrap
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from careervault_scraper import config, db
from careervault_scraper.store import Base

TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
"""Run the tests on this (emptied) Postgres database instead of a SQLite file per test."""


@pytest.fixture(autouse=True)
def settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """A fresh database and an empty drop-in folder per test; no scheduler, no key."""
    monkeypatch.setenv("SCRAPER_DB", TEST_DATABASE_URL or f"sqlite:///{tmp_path / 'scraper.db'}")
    monkeypatch.setenv("SCRAPER_EXTRA_SOURCES_DIR", str(tmp_path / "sources"))
    monkeypatch.setenv("SCRAPER_SCHEDULER_ENABLED", "false")
    monkeypatch.setenv("SCRAPER_TOKEN", "")
    monkeypatch.setenv("OPENROUTER_API_KEY", "")
    monkeypatch.delenv("SCRAPER_OPENROUTER_API_KEY", raising=False)
    (tmp_path / "sources").mkdir()
    for cached in (config.get_settings, db.get_engine, db.session_factory):
        cached.cache_clear()
    if TEST_DATABASE_URL:
        Base.metadata.drop_all(db.get_engine())
    db.init_db()
    yield config.get_settings()
    db.get_engine().dispose()
    for cached in (config.get_settings, db.get_engine, db.session_factory):
        cached.cache_clear()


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
def sources_dir(settings) -> Path:
    return settings.extra_sources_dir


FAKE_SOURCE = """
NAME = "Fake board"
URL = "https://jobs.example.com/"
DOMAINS = ("jobs.example.com",)
LINKS = {links!r}

def fetch_jobs():
    return [{{"link": link}} for link in LINKS]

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


def write_source(directory: Path, key: str = "fake", links: list[str] | None = None) -> Path:
    path = directory / f"{key}.py"
    path.write_text(textwrap.dedent(FAKE_SOURCE.format(links=links or [])))
    return path


def page(title: str, company: str, description: str = "We need a dev. Salary 10 000 - 12 000 PLN brutto. Remote.") -> str:
    return f"title: {title}\ncompany: {company}\ndescription: {description}\n"


@pytest.fixture
def client(settings):
    from careervault_scraper.api import create_app

    with TestClient(create_app(settings)) as c:
        yield c
