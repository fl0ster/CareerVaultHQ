"""Gecko Dynamics scraper: open roles of the Kraków software house, from
geckodynamics.com/careers (server-rendered). The board also lists management roles
(marketing, sales), so only software roles are kept."""

from __future__ import annotations

import re

import httpx
from bs4 import BeautifulSoup

from careervault_jobsources.fetch import HEADERS
from careervault_jobsources.sources._helpers import html_to_blocks, is_software_title, join_fields

NAME = "Gecko Dynamics"
BASE_URL = "https://geckodynamics.com"
URL = f"{BASE_URL}/careers"
DOMAINS = ("geckodynamics.com",)


def _text(el) -> str:
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)) if el else ""


def parse_jobs(html: str) -> list[dict]:
    """Job links of the listing page: the ``a.jobs-item`` tiles whose title (with the tile's
    category, e.g. "Software Engineering" / "Management") names a software role."""
    soup = BeautifulSoup(html, "html.parser")
    jobs: list[dict] = []
    seen: set[str] = set()
    for a in soup.select('a.jobs-item[href^="/careers/job-"]'):
        link = BASE_URL + a["href"]
        title = _text(a.select_one(".jobs-item__title"))
        category = _text(a.select_one(".jobs-item__type"))
        if link in seen or not is_software_title(f"{title} {category}"):
            continue
        seen.add(link)
        jobs.append({"link": link})
    return jobs


def fetch_jobs() -> list[dict]:
    resp = httpx.get(URL, headers=HEADERS, follow_redirects=True, timeout=30)
    resp.raise_for_status()
    return parse_jobs(resp.text)


def parse_title(html: str) -> str:
    """Job title of a single job page (the hero ``<h1>``)."""
    return _text(BeautifulSoup(html, "html.parser").find("h1"))


def parse_company(html: str) -> str:
    """Hiring company: always Gecko Dynamics (its own career site)."""
    return NAME


def parse_description(html: str) -> str:
    """Plain-text description of a single job page: the hero pills (employment type,
    location) and the ``section.job-content`` block (project, responsibilities,
    requirements, offer); the relocation info and the apply form are left out."""
    soup = BeautifulSoup(html, "html.parser")
    content = soup.select_one("section.job-content")
    pills = [_text(p) for p in soup.select(".job-hero-pill")]
    if content is None and not pills:
        return ""
    for el in (content or soup).find_all(["form", "script", "style"]):
        el.decompose()
    return join_fields(
        [
            ("Details", [p for p in pills if p]),
            ("Description:", html_to_blocks(str(content)) if content else ""),
        ]
    )
