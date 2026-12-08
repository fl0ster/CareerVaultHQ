"""Arbeitnow scraper: remote software/IT roles from the public Arbeitnow job board API
(https://www.arbeitnow.com/api/job-board-api). Job pages embed a schema.org JobPosting."""

from __future__ import annotations

import logging
import time

import httpx
from bs4 import BeautifulSoup

from careervault_jobsources import generic
from careervault_jobsources.fetch import HEADERS
from careervault_jobsources.sources._helpers import html_to_text, is_software_title, jsonld_jobposting

log = logging.getLogger(__name__)

NAME = "Arbeitnow"
URL = "https://www.arbeitnow.com/api/job-board-api"
DOMAINS = ("arbeitnow.com",)

REMOTE_ONLY = True
"""Keep only the listings the API flags ``remote`` (the API ignores a ``remote`` filter)."""
MAX_PAGES = 12
"""Newest first, ~300 jobs a page; the API rate-limits aggressive paging."""
PAGE_DELAY = 1.5
"""Seconds between page requests."""


def parse_jobs(data: dict) -> list[dict]:
    """Job links of one API page: remote software/IT roles."""
    jobs: list[dict] = []
    for job in data.get("data") or []:
        title = job.get("title") or ""
        link = job.get("url")
        if not title or not link:
            continue
        if REMOTE_ONLY and not job.get("remote"):
            continue
        if not is_software_title(title):
            continue
        jobs.append({"link": link})
    return jobs


def fetch_jobs() -> list[dict]:
    jobs: list[dict] = []
    for page in range(1, MAX_PAGES + 1):
        if page > 1:
            time.sleep(PAGE_DELAY)
        resp = httpx.get(URL, params={"page": page}, headers=HEADERS, timeout=60)
        if resp.status_code == 429:
            log.warning("Arbeitnow rate limited at page %d; keeping %d jobs", page, len(jobs))
            break
        resp.raise_for_status()
        data = resp.json()
        if not data.get("data"):
            break
        jobs.extend(parse_jobs(data))
        if not (data.get("links") or {}).get("next"):
            break
    return list({job["link"]: job for job in jobs}.values())


def parse_title(html: str) -> str:
    """Job title of a job page (its JSON-LD ``JobPosting``, else the ``<h1>``)."""
    return generic.parse_title(html)


def parse_company(html: str) -> str:
    """Hiring company of a job page (``JobPosting.hiringOrganization``)."""
    return generic.parse_company(html)


def parse_description(html: str) -> str:
    """The page's ``JobPosting`` as text (title, company, location, salary, description);
    without one, the ``div.prose`` body."""
    if jsonld_jobposting(html):
        return generic.parse_description(html)
    soup = BeautifulSoup(html, "html.parser")
    body = soup.select_one("div.prose.max-w-none")
    return html_to_text(body)


def parse_salary(html: str) -> dict | None:
    """``JobPosting.baseSalary`` (Arbeitnow fills it when the employer states a range)."""
    return generic.parse_salary(html)


def _job_tags(html: str) -> set[str]:
    """Tag buttons (``data-key``: "Remote", the role, the contract type) of the job's own
    header, not of the related jobs listed below it."""
    soup = BeautifulSoup(html, "html.parser")
    node = soup.find("h1", attrs={"itemprop": "title"})
    for _ in range(6):
        if node is None:
            break
        buttons = node.find_all("button", attrs={"data-key": True})
        if buttons:
            return {str(b["data-key"]).strip().lower() for b in buttons}
        node = node.parent
    return set()


def parse_work_mode(html: str) -> str | None:
    """``"remote"`` when the job header carries the Remote tag (the JSON-LD does not say),
    else what the description states."""
    if "remote" in _job_tags(html):
        return "remote"
    return generic.parse_work_mode(html)
