from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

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


@pytest.fixture
def sources_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty drop-in folder (``JOB_SOURCES_DIR``)."""
    path = tmp_path / "sources"
    path.mkdir()
    monkeypatch.setenv("JOB_SOURCES_DIR", str(path))
    return path


def write_source(directory: Path, key: str = "fake", links: list[str] | None = None) -> Path:
    path = directory / f"{key}.py"
    path.write_text(textwrap.dedent(FAKE_SOURCE.format(links=links or [])))
    return path


def page(title: str, company: str, description: str = "We need a dev. Salary 10 000 - 12 000 PLN brutto. Remote.") -> str:
    return f"title: {title}\ncompany: {company}\ndescription: {description}\n"
