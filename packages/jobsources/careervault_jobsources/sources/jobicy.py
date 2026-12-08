"""Jobicy scraper: remote listings from the public Jobicy API
(https://jobicy.com/api/v2/remote-jobs) in the board's software/IT industries. Job pages
embed a schema.org JobPosting with the full description."""

from __future__ import annotations

import html as htmllib
import logging

import httpx

from careervault_jobsources import generic
from careervault_jobsources.fetch import HEADERS

log = logging.getLogger(__name__)

NAME = "Jobicy"
URL = "https://jobicy.com/api/v2/remote-jobs"
DOMAINS = ("jobicy.com",)

INDUSTRIES = ("engineering", "admin", "data-science", "cybersecurity", "qa-testing")
"""Jobicy industry slugs of software/IT roles: Software Engineering, DevOps &
Infrastructure, Data Science & Analytics, Cybersecurity, QA & Testing."""
COUNT = 100
"""Max jobs per request (the newest ones)."""


def parse_jobs(data: dict) -> list[dict]:
    """Job links of one API response."""
    return [{"link": job["url"]} for job in data.get("jobs") or [] if job.get("url") and job.get("jobTitle")]


def fetch_jobs() -> list[dict]:
    """Newest jobs of every industry; raises only when every industry failed."""
    jobs: list[dict] = []
    errors: list[Exception] = []
    for industry in INDUSTRIES:
        try:
            resp = httpx.get(URL, params={"count": COUNT, "industry": industry}, headers=HEADERS, timeout=60)
            resp.raise_for_status()
            jobs.extend(parse_jobs(resp.json()))
        except (httpx.HTTPError, ValueError) as exc:
            log.warning("Jobicy industry %r failed: %s", industry, exc)
            errors.append(exc)
    if len(errors) == len(INDUSTRIES):
        raise errors[-1]
    return list({job["link"]: job for job in jobs}.values())


def _unescape(text: str) -> str:
    """Jobicy double-escapes entities in the JSON-LD title ("&amp;#8211;")."""
    for _ in range(3):
        unescaped = htmllib.unescape(text)
        if unescaped == text:
            break
        text = unescaped
    return text


def parse_title(html: str) -> str:
    return _unescape(generic.parse_title(html))


def parse_company(html: str) -> str:
    return _unescape(generic.parse_company(html))


def parse_description(html: str) -> str:
    return generic.parse_description(html)


def parse_salary(html: str) -> dict | None:
    return generic.parse_salary(html)


def parse_work_mode(html: str) -> str | None:
    return generic.parse_work_mode(html)
