"""Remote Game Jobs scraper: the board's RSS feed (https://remotegamejobs.com/feed.rss),
software/IT roles only. Job pages embed a schema.org JobPosting with the full description."""

from __future__ import annotations

import re

import httpx

from careervault_jobsources import generic
from careervault_jobsources.fetch import HEADERS
from careervault_jobsources.sources._helpers import is_software_title, parse_rss

NAME = "RemoteGameJobs"
URL = "https://remotegamejobs.com/feed.rss"
DOMAINS = ("remotegamejobs.com",)

_ROLE = re.compile(r"\bis hiring\s+(.+?)(?:\s*\(Remote Job\))?\s*$", re.I)


def _role(title: str) -> str:
    """The role of a feed title ("<Company> is hiring <Role> (Remote Job)")."""
    m = _ROLE.search(title)
    return m.group(1) if m else title


def parse_jobs(xml_text: str) -> list[dict]:
    """Job links of the RSS feed."""
    return [
        {"link": item["link"]}
        for item in parse_rss(xml_text)
        if item.get("link") and is_software_title(_role(item.get("title") or ""))
    ]


def fetch_jobs() -> list[dict]:
    resp = httpx.get(URL, headers=HEADERS, follow_redirects=True, timeout=60)
    resp.raise_for_status()
    return parse_jobs(resp.text)


def parse_title(html: str) -> str:
    return generic.parse_title(html)


def parse_company(html: str) -> str:
    return generic.parse_company(html)


def parse_description(html: str) -> str:
    return generic.parse_description(html)


def parse_salary(html: str) -> dict | None:
    return generic.parse_salary(html)


def parse_work_mode(html: str) -> str | None:
    return generic.parse_work_mode(html)
