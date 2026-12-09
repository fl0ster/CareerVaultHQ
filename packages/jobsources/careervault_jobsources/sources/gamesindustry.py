"""GamesIndustry.biz Jobs scraper: remote listings of https://jobs.gamesindustry.biz
(``?remote=1``), software/IT roles only. Job pages embed a schema.org JobPosting with the
full description."""

from __future__ import annotations

import httpx
from bs4 import BeautifulSoup

from careervault_jobsources import generic
from careervault_jobsources.fetch import HEADERS
from careervault_jobsources.sources._helpers import is_software_title

NAME = "GamesIndustry"
URL = "https://jobs.gamesindustry.biz/jobs?remote=1"
DOMAINS = ("jobs.gamesindustry.biz",)

MAX_PAGES = 10
"""Drupal pager: ``page=0`` is the first page."""


def parse_jobs(html: str) -> list[dict]:
    """Job links of one listing page (each job is linked twice: logo and title)."""
    soup = BeautifulSoup(html, "html.parser")
    jobs: dict[str, dict] = {}
    for a in soup.select("a.recruiter-job-link[href*='/job/']"):
        link = a["href"]
        title = a.get("title") or a.get_text(" ", strip=True)
        if link not in jobs and is_software_title(title):
            jobs[link] = {"link": link}
    return list(jobs.values())


def _page_links(html: str) -> set[str]:
    soup = BeautifulSoup(html, "html.parser")
    return {a["href"] for a in soup.select("a.recruiter-job-link[href*='/job/']")}


def fetch_jobs() -> list[dict]:
    jobs: dict[str, dict] = {}
    seen: set[str] = set()
    for page in range(MAX_PAGES):
        resp = httpx.get(URL, params={"page": page} if page else None, headers=HEADERS, follow_redirects=True, timeout=60)
        resp.raise_for_status()
        links = _page_links(resp.text)
        if not links - seen:
            break
        seen |= links
        for job in parse_jobs(resp.text):
            jobs.setdefault(job["link"], job)
    return list(jobs.values())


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
